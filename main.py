from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, Field
from typing import List, Optional
from fastapi import Query ,Depends
from auth import (authenticate_user, create_access_token, create_refresh_token, get_current_active_user,require_role,ACCESS_TOKEN_EXPIRE_MINUTES)
from fastapi import Response, HTTPException, Request
from datetime import timedelta
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
import redis
import json
import typing 
from typing import Optional
import datetime 

app = FastAPI(
    title="Library API",
    description="API REST pour gérer une bibliothèque de livres",
    version="1.0.0",
    contact={
        "name": "Lamis",
        "email": "lamis@example.com",
        "phone": "+1234567890",
        "url": "https://example.com/"
    },
    license_info={
        "name": "MIT License",
        "url": "https://opensource.org/licenses/MIT"
    }
)

async def rate_limit(request: Request):
    """Middleware rate limiting : 100 req/min par IP"""
    client_ip = request.client.host
    key = f"ratelimit:{client_ip}"
    
    # Incrémenter le compteur
    current = redis_client.incr(key)
    
    # Si c'est la première requête, définir l'expiration (1 minute)
    if current == 1:
        redis_client.expire(key, 60)
    
    # Vérifier le quota
    if current > 100:
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded. Max 100 requests per minute."
        )
    
    # Ajouter header avec quota restant
    remaining = 100 - current
    return {"X-RateLimit-Remaining": remaining}

# Appliquer à toutes les routes
@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    await rate_limit(request)
    response = await call_next(request)
    return response

# Modèle Pydantic 
class Book(BaseModel):
    id: Optional[int] = Field(None, description="ID unique (auto-généré)")
    title: str = Field(..., min_length=3, max_length=200, description="Titre du livre")
    author: str = Field(..., min_length=2, max_length=100, description="Auteur du livre")
    year: Optional[int] = Field(None, ge=1000, le=2100, description="Année de publication")
    genre: Optional[str] = Field(None, max_length=50, description="Genre littéraire")
    isbn: Optional[str] = Field(None, pattern=r"^\d{13}$", description=" ISBN-13")
    
    class Config:
        json_schema_extra = {
            "example": {
                "title": "1984",
                "author": "George Orwell",
                "year": 1949,
                "genre": "Science-fiction dystopique",
                "isbn": "978-0451524935"
            }
        }

class PaginatedResponse(BaseModel):
    data: List[Book]
    pagination: dict = Field(..., description="Pagination details")

# Base de données simulée (en mémoire)
books_db: List[dict] = []
next_id = 1

# Route racine
@app.get("/", tags=["Root"])
def read_root():
    return {
        "message": "Bienvenue sur l'API Library",
        "version": "1.0.0",
        "endpoints": {
            "docs": "/docs",
            "books": "/books"
        }
    }

# À vous de jouer ! Implémentez les routes suivantes :
redis_client = redis.Redis(host='localhost', port=6379, db=0, decode_responses=True,socket_connect_timeout=5)

try:
    redis_client.ping()
    print("Connexion à Redis réussie")
except redis.ConnectionError:
    print("Impossible de se connecter à Redis")


# GET /books - liste tous les livres, avec filtrage par auteur
from fastapi import Query

# GET /books - liste, filtrage par auteur et recherche dans le titre
@app.get("/books", response_model=PaginatedResponse)
async def list_books(
    page: int = 1,
    limit: int = 20,
    author: Optional[str] = None
):
    # Clé de cache incluant les paramètres de requête
    cache_key = f"books:page:{page}:limit:{limit}:author:{author or 'all'}"
    
    # Vérifier cache
    cached = redis_client.get(cache_key)
    if cached:
        print("✅ CACHE HIT - Books list")
        return json.loads(cached)
    
    print("❌ CACHE MISS - Query DB")
    
    # Requête DB + filtrage + pagination
    filtered_books = books_db
    if author:
        filtered_books = [b for b in filtered_books if author.lower() in b["author"].lower()]
    
    total = len(filtered_books)
    offset = (page - 1) * limit
    paginated = filtered_books[offset:offset + limit]
    
    response = {
        "data": paginated,
        "pagination": {
            "page": page,
            "limit": limit,
            "total": total,
            "pages": (total + limit - 1) // limit
        }
    }
    
    # Mettre en cache (TTL court : 1 minute pour listings)
    redis_client.setex(
        cache_key,
        timedelta(minutes=1),
        json.dumps(response)
    )
    
    return response


# GET /books/{book_id}
@app.get("/books/{book_id}", response_model=Book)
async def get_book(book_id: int):
    cache_key = f"book:{book_id}"
    
    # 1. Vérifier le cache
    cached = redis_client.get(cache_key)
    if cached:
        print(f"✅ CACHE HIT - Book {book_id}")
        return json.loads(cached)
    
    # 2. Cache MISS : requête DB
    print(f"❌ CACHE MISS - Query DB for book {book_id}")
    book = None
    for b in books_db:
        if b["id"] == book_id:
            book = b
            break
    
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    
    # 3. Mettre en cache (expire dans 5 minutes)
    redis_client.setex(
        cache_key,
        timedelta(minutes=5),
        json.dumps(book)
    )
    
    return book


# POST /books
@app.post("/books", response_model=Book, status_code=status.HTTP_201_CREATED, tags=["Books"],summary="Ajouter un nouveau livre",description="Cette route permet d'ajouter un nouveau livre à la bibliothèque. Le corps de la requête doit contenir les informations du livre au format JSON, y compris le titre, l'auteur, l'année de publication, le genre et l'ISBN. L'ID du livre est auto-généré et renvoyé dans la réponse avec un code de statut 201 Created.",responses={201: {"description": "Livre créé avec succès"},400: {"description": "Requête invalide"}})
def create_book(book: Book ,response: Response, current_user = Depends(get_current_active_user)):
    global next_id  
    book.id = next_id
    next_id += 1
    books_db.append(book.dict()) 
    response.headers["Location"] = f"/books/{book.id}"
    return book



# PUT /books/{book_id}

@app.put("/books/{book_id}", response_model=Book)
async def update_book(book_id: int, book_update: Book):
    # 1. Mettre à jour en DB
    for i, book in enumerate(books_db):
        if book["id"] == book_id:
            book_update.id = book_id
            books_db[i] = book_update.dict()
            
            # 2. INVALIDER LE CACHE
            cache_key = f"book:{book_id}"
            redis_client.delete(cache_key)
            print(f"🗑️ Cache invalidé pour book {book_id}")
            
            return book_update
    
    raise HTTPException(status_code=404, detail="Book not found")



# PATCH /books/{book_id}
@app.patch("/books/{book_id}", response_model=Book, tags=["Books"],summary="Mettre à jour un livre existant",description="Cette route permet de mettre à jour un livre existant. Le corps de la requête doit contenir les informations du livre au format JSON. Seuls les champs fournis seront mis à jour.",responses={200: {"description": "Livre mis à jour avec succès"},404: {"description": "Livre non trouvé"}} )
def update_book(book_id: int, book_update: Book, current_user = Depends(get_current_active_user)):   
    for book in books_db:
        if book["id"] == book_id:
            updated_b= book_update.dict(exclude_unset=True) 
            book.update(updated_b) 
            return book
    raise HTTPException(status_code=404)



# DELETE /books/{book_id}
@app.delete("/books/{book_id}", status_code=204)
async def delete_book(book_id: int):
    for i, book in enumerate(books_db):
        if book["id"] == book_id:
            books_db.pop(i)
            
            # Invalider le cache
            cache_key = f"book:{book_id}"
            redis_client.delete(cache_key)
            
            return
    
    raise HTTPException(status_code=404, detail="Book not found")


# authentification

@app.get("/auth/me", tags=["Auth"])
def get_me(current_user = Depends(get_current_active_user)):
    return current_user
@app.post("/auth/login", tags=["Auth"])
def login(form_data: OAuth2PasswordRequestForm = Depends()):
    
    user = authenticate_user(form_data.username, form_data.password)
    
    if not user:
        raise HTTPException(status_code=401, detail="Invalid credentials")

    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)

    access_token = create_access_token(
        data={
            "sub": user.username,
            "user_id": user.id,
            "role": user.role
        },
        expires_delta=access_token_expires,
    )

    refresh_token = create_refresh_token(
        data={
            "sub": user.username,
            "user_id": user.id,
            "role": user.role
        }
    )

    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
    }