from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity
import numpy as np

# Cargamos el modelo preentrenado
modelo = SentenceTransformer('all-MiniLM-L6-v2')

# Datos de prueba — después los reemplazás con los de Supabase
empleos = [
    {"id": 1, "puesto": "Cocinero", "descripcion": "Cocinero para restaurante, experiencia en cocina caliente", "rubro": "Gastronomía"},
    {"id": 2, "puesto": "Chef de cocina", "descripcion": "Chef de cocina para restaurante, experiencia en cocina internacional", "rubro": "Gastronomía"},
    {"id": 3, "puesto": "Repostero", "descripcion": "Repostero para pastelería, experiencia en postres y pasteles", "rubro": "Gastronomía"},
    {"id": 4, "puesto": "Albañil", "descripcion": "Albañil para obra en construcción, experiencia en mampostería", "rubro": "Construcción"},
    {"id": 5, "puesto": "Plomero", "descripcion": "Plomero con experiencia en instalaciones y reparaciones", "rubro": "Construcción"},
    {"id": 6, "puesto": "Vendedor", "descripcion": "Vendedor con experiencia en ventas minoristas", "rubro": "Ventas"},
    {"id": 7, "puesto": "Repositor de supermercado", "descripcion": "Repositor de supermercado con experiencia en organización de productos", "rubro": "Ventas"},
]

# Convertimos cada puesto en un vector
textos = [e.get("descripcion", e["puesto"]) for e in empleos]
vectores = modelo.encode(textos)

# Dado un empleo, encontrar los más similares
def recomendar(indice, top=3):
    similitudes = cosine_similarity([vectores[indice]], vectores)[0]
    similitudes[indice] = -1  # excluimos el mismo empleo
    indices_top = np.argsort(similitudes)[::-1][:top]
    
    print(f"\nEmpleo: {empleos[indice]['puesto']}")
    print("Recomendaciones:")
    for i in indices_top:
        print(f"  → {empleos[i]['puesto']} (similitud: {similitudes[i]:.2f})")

# Probamos
recomendar(0)  # Cocinero
recomendar(3)  # Albañil