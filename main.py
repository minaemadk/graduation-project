<<<<<<< HEAD
# main.py
from fastapi import FastAPI
from routers import documents
from users import router as users_router

app = FastAPI(title="Backend Project API", version="1.0")

app.include_router(users_router)
app.include_router(documents.router)

@app.get("/")
def read_root():
=======
# main.py
from fastapi import FastAPI
from users import router as users_router

app = FastAPI(title="Backend Project API", version="1.0")


app.include_router(users_router)


@app.get("/")
def read_root():
>>>>>>> 6ac0f8c961c53d812e462cc1e87967411bed915a
  return {"message": "Welcome to the Backend API Task!"}