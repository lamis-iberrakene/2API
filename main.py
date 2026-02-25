from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, Field
from typing import List, Optional
from fastapi import Query ,Depends
from auth import (authenticate_user, create_access_token, create_refresh_token, get_current_active_user,require_role,ACCESS_TOKEN_EXPIRE_MINUTES)
from fastapi import Response
from datetime import timedelta
from fastapi.security import OAuth2PasswordBearer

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
# Route me

@app.get("/auth/me", tags=["Auth"])
def get_me(current_user = Depends(get_current_active_user)):
    return current_user


# GET /books - liste tous les livres, avec filtrage par auteur
from fastapi import Query

# GET /books - liste, filtrage par auteur et recherche dans le titre
@app.get("/books", response_model=List[Book], tags=["Books"],summary="Récupérer la liste des livres avec options de filtrage et de tri",description="Cette route permet de récupérer la liste des livres avec des options de filtrage par auteur, de recherche dans le titre, de tri et de pagination.\n\n- **author**: Filtrer les livres par nom d'auteur (partiel ou complet).\n- **search**: Rechercher des livres dont le titre contient une chaîne de caractères spécifique.\n- **sort**: Trier les résultats par un champ spécifique (title, author, year).\n- **order**: Définir l'ordre de tri (ascendant ou descendant).\n- **page**: Numéro de page pour la pagination (par défaut 1).\n- **limit**: Nombre d'éléments par page pour la pagination (par défaut 10).",responses={200: {"description": "Liste des livres récupérée avec succès"},400: {"description": "Requête invalide"}})

def get_books(
    author: Optional[str] = Query(None, description="Filtrer par auteur"),
    search: Optional[str] = Query(None, description="Recherche dans le titre"),
    sort: Optional[str] = Query(None, description="Champ de tri (title, author, year)"),
    order: str = Query("asc", description="Ordre de tri: asc ou desc"),
    page: int = Query(1, ge=1, description="Numéro de page"),
    limit: int = Query(10, ge=1, description="Nombre d'éléments par page"),
    current_user = Depends(get_current_active_user)
):
    results = books_db

    # Filtrage par auteur
    if author:
        results = [book for book in results if author.lower() in book["author"].lower()]

    # Recherche dans le titre
    if search:
        results = [book for book in results if search.lower() in book["title"].lower()]

    # Tri
    if sort:
        reverse = order.lower() == "desc"
        try:
            results = sorted(results, key=lambda x: x.get(sort), reverse=reverse)
        except Exception:
            raise HTTPException(status_code=400, detail="Champ de tri invalide")

    # Pagination
    start = (page - 1) * limit
    end = start + limit
    paginated_results = results[start:end]

    return paginated_results


# GET /books/{book_id}
@app.get("/books/{book_id}", response_model=Book, tags=["Books"])
def get_book(book_id: int ,current_user = Depends(get_current_active_user)):
    for book in books_db:
        if book["id"] == book_id:
            return book
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)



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

@app.put("/books/{book_id}", response_model=Book, tags=["Books"],summary="Remplacer un livre existant",description="Cette route permet de remplacer un livre existant par un nouveau. Le corps de la requête doit contenir les informations complètes du livre au format JSON. L'ID du livre est conservé.",responses={200: {"description": "Livre remplacé avec succès"},404: {"description": "Livre non trouvé"}})
def replace_book(book_id: int, book_update: Book, current_user = Depends(get_current_active_user)):
    for book in books_db:
        if book["id"] == book_id:
            
            book_update.id = book_id
            book.clear()          
            book.update(book_update.dict()) 
            return book_update
    raise HTTPException(status_code=404)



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
@app.delete("/books/{book_id}", status_code=204, tags=["Books"],summary="Supprimer un livre",description="Cette route permet de supprimer un livre de la bibliothèque en utilisant son ID. Si le livre est trouvé et supprimé avec succès, la route renvoie un code de statut 204 No Content. Si le livre n'est pas trouvé, elle renvoie un code de statut 404 Not Found.",responses={204: {"description": "Livre supprimé avec succès"},404: {"description": "Livre non trouvé"}})
def delete_book(book_id: int, current_user = Depends(require_role("admin"))):
    for index, book in enumerate(books_db):
        if book["id"] == book_id:
            books_db.pop(index) 
            return  
        

from fastapi.security import OAuth2PasswordRequestForm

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