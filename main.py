from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, Field
from typing import List, Optional
from fastapi import Query  
from fastapi import Response

app = FastAPI(
    title="Library API",
    description="API REST pour gérer une bibliothèque de livres",
    version="1.0.0"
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
# GET /books


# GET /books - liste tous les livres, avec filtrage par auteur
from fastapi import Query

# GET /books - liste, filtrage par auteur et recherche dans le titre
@app.get("/books", response_model=List[Book], tags=["Books"])
def get_books(
    author: Optional[str] = Query(None, description="Filtrer par auteur"),
    search: Optional[str] = Query(None, description="Recherche dans le titre"),
    sort: Optional[str] = Query(None, description="Champ de tri (title, author, year)"),
    order: str = Query("asc", description="Ordre de tri: asc ou desc"),
    page: int = Query(1, ge=1, description="Numéro de page"),
    limit: int = Query(10, ge=1, description="Nombre d'éléments par page")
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
def get_book(book_id: int):
    for book in books_db:
        if book["id"] == book_id:
            return book
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)



# POST /books
@app.post("/books", response_model=Book, status_code=status.HTTP_201_CREATED, tags=["Books"])
def create_book(book: Book ,response: Response):
    global next_id  
    book.id = next_id
    next_id += 1
    books_db.append(book.dict()) 
    response.headers["Location"] = f"/books/{book.id}"
    return book



# PUT /books/{book_id}

@app.put("/books/{book_id}", response_model=Book, tags=["Books"])
def replace_book(book_id: int, book_update: Book):
    for book in books_db:
        if book["id"] == book_id:
            
            book_update.id = book_id
            book.clear()          
            book.update(book_update.dict()) 
            return book_update
    raise HTTPException(status_code=404)



# PATCH /books/{book_id}
@app.patch("/books/{book_id}", response_model=Book, tags=["Books"])
def update_book(book_id: int, book_update: Book):   
    for book in books_db:
        if book["id"] == book_id:
            updated_b= book_update.dict(exclude_unset=True) 
            book.update(updated_b) 
            return book
    raise HTTPException(status_code=404)



# DELETE /books/{book_id}
@app.delete("/books/{book_id}", status_code=204, tags=["Books"])
def delete_book(book_id: int):
    for index, book in enumerate(books_db):
        if book["id"] == book_id:
            books_db.pop(index) 
            return  