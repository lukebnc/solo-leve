from fastapi import FastAPI, APIRouter, HTTPException, Depends, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict, EmailStr
from typing import List, Optional, Dict, Any
import uuid
from datetime import datetime, timezone, timedelta
import bcrypt
import jwt

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# JWT Config
JWT_SECRET = os.environ.get('JWT_SECRET', 'solo-leveling-secret-key-hunter-system')
JWT_ALGORITHM = 'HS256'
JWT_EXPIRATION_HOURS = 24 * 7

# Create the main app without a prefix
app = FastAPI(title="Solo Leveling Hunter System")
api_router = APIRouter(prefix="/api")
security = HTTPBearer()

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# ==================== MODELS ====================

class UserStats(BaseModel):
    strength: int = 10
    agility: int = 10
    vitality: int = 10
    intelligence: int = 10
    perception: int = 10

class User(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    username: str
    email: str
    password_hash: str
    level: int = 1
    xp: int = 0
    xp_to_next_level: int = 100
    rank: str = "E"
    title: str = "Novato"
    stats: UserStats = Field(default_factory=UserStats)
    titles_unlocked: List[str] = Field(default_factory=lambda: ["Novato"])
    achievements: List[str] = Field(default_factory=list)
    total_exercises_completed: int = 0
    current_streak: int = 0
    longest_streak: int = 0
    punishment_exercises: int = 0
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

class UserRegister(BaseModel):
    username: str
    email: EmailStr
    password: str

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserPublic(BaseModel):
    id: str
    username: str
    level: int
    xp: int
    xp_to_next_level: int
    rank: str
    title: str
    stats: UserStats
    titles_unlocked: List[str]
    achievements: List[str]
    total_exercises_completed: int
    current_streak: int
    longest_streak: int
    punishment_exercises: int

class DailyQuest(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    date: str
    exercises: List[Dict[str, Any]]
    completed: bool = False
    failed: bool = False
    punishment_given: bool = False
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

class ExerciseComplete(BaseModel):
    quest_id: str
    exercise_index: int

class Achievement(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    name: str
    description: str
    icon: str
    requirement_type: str
    requirement_value: int

# ==================== HELPER FUNCTIONS ====================

def get_exercises_for_level(level: int) -> List[Dict[str, Any]]:
    """Get exercises based on user level - Progressive difficulty"""
    if level <= 5:
        return [
            {"name": "Flexiones", "target": 10, "completed": 0, "done": False, "icon": "dumbbell", "xp": 15, "stat": "strength"},
            {"name": "Sentadillas", "target": 10, "completed": 0, "done": False, "icon": "footprints", "xp": 15, "stat": "agility"},
            {"name": "Abdominales", "target": 10, "completed": 0, "done": False, "icon": "flame", "xp": 15, "stat": "vitality"},
            {"name": "Bicicleta", "target": 5, "completed": 0, "done": False, "icon": "bike", "xp": 25, "stat": "agility", "unit": "km"}
        ]
    elif level <= 10:
        return [
            {"name": "Flexiones", "target": 25, "completed": 0, "done": False, "icon": "dumbbell", "xp": 25, "stat": "strength"},
            {"name": "Sentadillas", "target": 25, "completed": 0, "done": False, "icon": "footprints", "xp": 25, "stat": "agility"},
            {"name": "Abdominales", "target": 25, "completed": 0, "done": False, "icon": "flame", "xp": 25, "stat": "vitality"},
            {"name": "Bicicleta", "target": 7, "completed": 0, "done": False, "icon": "bike", "xp": 35, "stat": "agility", "unit": "km"}
        ]
    elif level <= 20:
        return [
            {"name": "Flexiones", "target": 50, "completed": 0, "done": False, "icon": "dumbbell", "xp": 40, "stat": "strength"},
            {"name": "Sentadillas", "target": 50, "completed": 0, "done": False, "icon": "footprints", "xp": 40, "stat": "agility"},
            {"name": "Abdominales", "target": 50, "completed": 0, "done": False, "icon": "flame", "xp": 40, "stat": "vitality"},
            {"name": "Correr", "target": 5, "completed": 0, "done": False, "icon": "run", "xp": 50, "stat": "agility", "unit": "km"}
        ]
    elif level <= 30:
        return [
            {"name": "Flexiones", "target": 75, "completed": 0, "done": False, "icon": "dumbbell", "xp": 55, "stat": "strength"},
            {"name": "Sentadillas", "target": 75, "completed": 0, "done": False, "icon": "footprints", "xp": 55, "stat": "agility"},
            {"name": "Abdominales", "target": 75, "completed": 0, "done": False, "icon": "flame", "xp": 55, "stat": "vitality"},
            {"name": "Correr", "target": 7, "completed": 0, "done": False, "icon": "run", "xp": 65, "stat": "agility", "unit": "km"}
        ]
    else:
        # Level 31+ - Full Sung Jin-Woo workout
        return [
            {"name": "Flexiones", "target": 100, "completed": 0, "done": False, "icon": "dumbbell", "xp": 75, "stat": "strength"},
            {"name": "Sentadillas", "target": 100, "completed": 0, "done": False, "icon": "footprints", "xp": 75, "stat": "agility"},
            {"name": "Abdominales", "target": 100, "completed": 0, "done": False, "icon": "flame", "xp": 75, "stat": "vitality"},
            {"name": "Correr", "target": 10, "completed": 0, "done": False, "icon": "run", "xp": 100, "stat": "agility", "unit": "km"}
        ]

def get_rank_for_level(level: int) -> str:
    """Get rank based on level"""
    if level <= 10:
        return "E"
    elif level <= 20:
        return "D"
    elif level <= 30:
        return "C"
    elif level <= 40:
        return "B"
    elif level <= 50:
        return "A"
    else:
        return "S"

def get_xp_for_next_level(level: int) -> int:
    """Calculate XP needed for next level"""
    return int(100 * (1.2 ** (level - 1)))

def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()

def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode(), hashed.encode())

def create_token(user_id: str) -> str:
    payload = {
        "user_id": user_id,
        "exp": datetime.now(timezone.utc) + timedelta(hours=JWT_EXPIRATION_HOURS)
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    try:
        payload = jwt.decode(credentials.credentials, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user_id = payload.get("user_id")
        user = await db.users.find_one({"id": user_id}, {"_id": 0})
        if not user:
            raise HTTPException(status_code=401, detail="Usuario no encontrado")
        return user
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expirado")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Token inválido")

# ==================== ACHIEVEMENTS ====================

ALL_ACHIEVEMENTS = [
    {"id": "first_quest", "name": "Primera Misión", "description": "Completa tu primera misión diaria", "icon": "sword", "requirement_type": "quests_completed", "requirement_value": 1},
    {"id": "level_5", "name": "Despertar", "description": "Alcanza el nivel 5", "icon": "zap", "requirement_type": "level", "requirement_value": 5},
    {"id": "level_10", "name": "Cazador Novato", "description": "Alcanza el nivel 10", "icon": "shield", "requirement_type": "level", "requirement_value": 10},
    {"id": "level_20", "name": "Cazador Intermedio", "description": "Alcanza el nivel 20", "icon": "target", "requirement_type": "level", "requirement_value": 20},
    {"id": "level_30", "name": "Cazador Avanzado", "description": "Alcanza el nivel 30", "icon": "crown", "requirement_type": "level", "requirement_value": 30},
    {"id": "level_50", "name": "Monarca", "description": "Alcanza el nivel 50", "icon": "skull", "requirement_type": "level", "requirement_value": 50},
    {"id": "streak_3", "name": "Consistente", "description": "Mantén una racha de 3 días", "icon": "flame", "requirement_type": "streak", "requirement_value": 3},
    {"id": "streak_7", "name": "Dedicado", "description": "Mantén una racha de 7 días", "icon": "flame", "requirement_type": "streak", "requirement_value": 7},
    {"id": "streak_30", "name": "Imparable", "description": "Mantén una racha de 30 días", "icon": "flame", "requirement_type": "streak", "requirement_value": 30},
    {"id": "exercises_100", "name": "Centurión", "description": "Completa 100 ejercicios", "icon": "dumbbell", "requirement_type": "exercises", "requirement_value": 100},
    {"id": "exercises_500", "name": "Guerrero", "description": "Completa 500 ejercicios", "icon": "dumbbell", "requirement_type": "exercises", "requirement_value": 500},
    {"id": "exercises_1000", "name": "Leyenda", "description": "Completa 1000 ejercicios", "icon": "dumbbell", "requirement_type": "exercises", "requirement_value": 1000},
]

ALL_TITLES = [
    {"name": "Novato", "requirement": "level", "value": 1},
    {"name": "Aprendiz", "requirement": "level", "value": 5},
    {"name": "Cazador E", "requirement": "level", "value": 10},
    {"name": "Cazador D", "requirement": "level", "value": 20},
    {"name": "Cazador C", "requirement": "level", "value": 30},
    {"name": "Cazador B", "requirement": "level", "value": 40},
    {"name": "Cazador A", "requirement": "level", "value": 50},
    {"name": "Cazador S", "requirement": "level", "value": 60},
    {"name": "Monarca de las Sombras", "requirement": "level", "value": 100},
]

async def check_and_grant_achievements(user: dict) -> List[str]:
    """Check and grant new achievements"""
    new_achievements = []
    
    for achievement in ALL_ACHIEVEMENTS:
        if achievement["id"] in user.get("achievements", []):
            continue
            
        granted = False
        if achievement["requirement_type"] == "level":
            if user.get("level", 1) >= achievement["requirement_value"]:
                granted = True
        elif achievement["requirement_type"] == "streak":
            if user.get("current_streak", 0) >= achievement["requirement_value"]:
                granted = True
        elif achievement["requirement_type"] == "exercises":
            if user.get("total_exercises_completed", 0) >= achievement["requirement_value"]:
                granted = True
        elif achievement["requirement_type"] == "quests_completed":
            count = await db.daily_quests.count_documents({"user_id": user["id"], "completed": True})
            if count >= achievement["requirement_value"]:
                granted = True
        
        if granted:
            new_achievements.append(achievement["id"])
    
    if new_achievements:
        await db.users.update_one(
            {"id": user["id"]},
            {"$push": {"achievements": {"$each": new_achievements}}}
        )
    
    return new_achievements

async def check_and_grant_titles(user: dict) -> Optional[str]:
    """Check and grant new titles"""
    new_title = None
    new_titles = []
    
    for title_info in ALL_TITLES:
        if title_info["name"] in user.get("titles_unlocked", []):
            continue
        
        if title_info["requirement"] == "level" and user.get("level", 1) >= title_info["value"]:
            new_titles.append(title_info["name"])
            new_title = title_info["name"]
    
    if new_titles:
        await db.users.update_one(
            {"id": user["id"]},
            {
                "$push": {"titles_unlocked": {"$each": new_titles}},
                "$set": {"title": new_title}
            }
        )
    
    return new_title

# ==================== AUTH ROUTES ====================

@api_router.post("/auth/register")
async def register(data: UserRegister):
    # Check if email exists
    existing = await db.users.find_one({"email": data.email})
    if existing:
        raise HTTPException(status_code=400, detail="Email ya registrado")
    
    # Check if username exists
    existing_username = await db.users.find_one({"username": data.username})
    if existing_username:
        raise HTTPException(status_code=400, detail="Nombre de usuario ya existe")
    
    user = User(
        username=data.username,
        email=data.email,
        password_hash=hash_password(data.password)
    )
    
    doc = user.model_dump()
    await db.users.insert_one(doc)
    
    token = create_token(user.id)
    
    return {
        "token": token,
        "user": UserPublic(**doc).model_dump()
    }

@api_router.post("/auth/login")
async def login(data: UserLogin):
    user = await db.users.find_one({"email": data.email}, {"_id": 0})
    if not user:
        raise HTTPException(status_code=401, detail="Credenciales inválidas")
    
    if not verify_password(data.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Credenciales inválidas")
    
    token = create_token(user["id"])
    
    return {
        "token": token,
        "user": UserPublic(**user).model_dump()
    }

@api_router.get("/auth/me")
async def get_me(current_user: dict = Depends(get_current_user)):
    return UserPublic(**current_user).model_dump()

# ==================== QUEST ROUTES ====================

@api_router.get("/quests/daily")
async def get_daily_quest(current_user: dict = Depends(get_current_user)):
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    
    # Check for existing quest
    quest = await db.daily_quests.find_one(
        {"user_id": current_user["id"], "date": today},
        {"_id": 0}
    )
    
    if quest:
        return quest
    
    # Create new daily quest
    exercises = get_exercises_for_level(current_user.get("level", 1))
    new_quest = DailyQuest(
        user_id=current_user["id"],
        date=today,
        exercises=exercises
    )
    
    doc = new_quest.model_dump()
    await db.daily_quests.insert_one(doc)
    
    # Return the document without MongoDB's _id field
    return new_quest.model_dump()

@api_router.post("/quests/complete-exercise")
async def complete_exercise(data: ExerciseComplete, current_user: dict = Depends(get_current_user)):
    quest = await db.daily_quests.find_one(
        {"id": data.quest_id, "user_id": current_user["id"]},
        {"_id": 0}
    )
    
    if not quest:
        raise HTTPException(status_code=404, detail="Misión no encontrada")
    
    if quest["completed"] or quest["failed"]:
        raise HTTPException(status_code=400, detail="Misión ya completada o fallida")
    
    exercises = quest["exercises"]
    if data.exercise_index >= len(exercises):
        raise HTTPException(status_code=400, detail="Ejercicio inválido")
    
    exercise = exercises[data.exercise_index]
    if exercise["done"]:
        raise HTTPException(status_code=400, detail="Ejercicio ya completado")
    
    # Mark exercise as done
    exercises[data.exercise_index]["completed"] = exercise["target"]
    exercises[data.exercise_index]["done"] = True
    
    # Grant XP and update stats
    xp_gained = exercise.get("xp", 20)
    stat_to_update = exercise.get("stat", "strength")
    
    new_xp = current_user.get("xp", 0) + xp_gained
    new_level = current_user.get("level", 1)
    xp_to_next = current_user.get("xp_to_next_level", 100)
    
    level_up = False
    while new_xp >= xp_to_next:
        new_xp -= xp_to_next
        new_level += 1
        xp_to_next = get_xp_for_next_level(new_level)
        level_up = True
    
    new_rank = get_rank_for_level(new_level)
    
    # Update user stats
    stats_update = {f"stats.{stat_to_update}": current_user.get("stats", {}).get(stat_to_update, 10) + 1}
    
    await db.users.update_one(
        {"id": current_user["id"]},
        {
            "$set": {
                "xp": new_xp,
                "level": new_level,
                "xp_to_next_level": xp_to_next,
                "rank": new_rank,
                **stats_update
            },
            "$inc": {"total_exercises_completed": 1}
        }
    )
    
    # Check if all exercises are done
    all_done = all(ex["done"] for ex in exercises)
    if all_done:
        await db.daily_quests.update_one(
            {"id": data.quest_id},
            {"$set": {"exercises": exercises, "completed": True}}
        )
        # Update streak
        new_streak = current_user.get("current_streak", 0) + 1
        longest = max(current_user.get("longest_streak", 0), new_streak)
        await db.users.update_one(
            {"id": current_user["id"]},
            {"$set": {"current_streak": new_streak, "longest_streak": longest}}
        )
    else:
        await db.daily_quests.update_one(
            {"id": data.quest_id},
            {"$set": {"exercises": exercises}}
        )
    
    # Check achievements
    updated_user = await db.users.find_one({"id": current_user["id"]}, {"_id": 0})
    new_achievements = await check_and_grant_achievements(updated_user)
    new_title = await check_and_grant_titles(updated_user)
    
    return {
        "success": True,
        "xp_gained": xp_gained,
        "level_up": level_up,
        "new_level": new_level,
        "quest_completed": all_done,
        "new_achievements": new_achievements,
        "new_title": new_title
    }

@api_router.post("/quests/fail")
async def fail_quest(current_user: dict = Depends(get_current_user)):
    """Mark yesterday's quest as failed and apply punishment"""
    yesterday = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")
    
    quest = await db.daily_quests.find_one(
        {"user_id": current_user["id"], "date": yesterday, "completed": False, "punishment_given": False},
        {"_id": 0}
    )
    
    if not quest:
        return {"message": "No hay misiones pendientes de castigo"}
    
    # Calculate punishment
    incomplete_exercises = sum(1 for ex in quest["exercises"] if not ex["done"])
    xp_penalty = incomplete_exercises * 10
    extra_exercises = incomplete_exercises * 5
    
    # Apply punishment
    new_xp = max(0, current_user.get("xp", 0) - xp_penalty)
    
    await db.users.update_one(
        {"id": current_user["id"]},
        {
            "$set": {"xp": new_xp, "current_streak": 0},
            "$inc": {"punishment_exercises": extra_exercises}
        }
    )
    
    await db.daily_quests.update_one(
        {"id": quest["id"]},
        {"$set": {"failed": True, "punishment_given": True}}
    )
    
    return {
        "punishment_applied": True,
        "xp_lost": xp_penalty,
        "extra_exercises": extra_exercises,
        "message": f"Has perdido {xp_penalty} XP y debes completar {extra_exercises} ejercicios extra"
    }

@api_router.get("/quests/history")
async def get_quest_history(current_user: dict = Depends(get_current_user)):
    quests = await db.daily_quests.find(
        {"user_id": current_user["id"]},
        {"_id": 0}
    ).sort("date", -1).limit(30).to_list(30)
    
    return quests

# ==================== ACHIEVEMENTS ROUTES ====================

@api_router.get("/achievements")
async def get_achievements(current_user: dict = Depends(get_current_user)):
    user_achievements = current_user.get("achievements", [])
    
    result = []
    for achievement in ALL_ACHIEVEMENTS:
        result.append({
            **achievement,
            "unlocked": achievement["id"] in user_achievements
        })
    
    return result

@api_router.get("/titles")
async def get_titles(current_user: dict = Depends(get_current_user)):
    user_titles = current_user.get("titles_unlocked", [])
    current_title = current_user.get("title", "Novato")
    
    result = []
    for title in ALL_TITLES:
        result.append({
            **title,
            "unlocked": title["name"] in user_titles,
            "equipped": title["name"] == current_title
        })
    
    return result

@api_router.post("/titles/equip/{title_name}")
async def equip_title(title_name: str, current_user: dict = Depends(get_current_user)):
    if title_name not in current_user.get("titles_unlocked", []):
        raise HTTPException(status_code=400, detail="Título no desbloqueado")
    
    await db.users.update_one(
        {"id": current_user["id"]},
        {"$set": {"title": title_name}}
    )
    
    return {"success": True, "title": title_name}

# ==================== RANKING ROUTES ====================

@api_router.get("/ranking")
async def get_ranking():
    users = await db.users.find(
        {},
        {"_id": 0, "password_hash": 0}
    ).sort([("level", -1), ("xp", -1)]).limit(100).to_list(100)
    
    ranking = []
    for i, user in enumerate(users):
        ranking.append({
            "position": i + 1,
            "username": user.get("username"),
            "level": user.get("level", 1),
            "rank": user.get("rank", "E"),
            "title": user.get("title", "Novato"),
            "total_exercises": user.get("total_exercises_completed", 0)
        })
    
    return ranking

# ==================== STATS ROUTES ====================

@api_router.get("/stats")
async def get_stats(current_user: dict = Depends(get_current_user)):
    total_quests = await db.daily_quests.count_documents({"user_id": current_user["id"]})
    completed_quests = await db.daily_quests.count_documents({"user_id": current_user["id"], "completed": True})
    
    return {
        "stats": current_user.get("stats", {}),
        "level": current_user.get("level", 1),
        "xp": current_user.get("xp", 0),
        "xp_to_next_level": current_user.get("xp_to_next_level", 100),
        "rank": current_user.get("rank", "E"),
        "title": current_user.get("title", "Novato"),
        "total_exercises_completed": current_user.get("total_exercises_completed", 0),
        "current_streak": current_user.get("current_streak", 0),
        "longest_streak": current_user.get("longest_streak", 0),
        "total_quests": total_quests,
        "completed_quests": completed_quests,
        "completion_rate": round((completed_quests / total_quests * 100) if total_quests > 0 else 0, 1)
    }

@api_router.get("/")
async def root():
    return {"message": "Solo Leveling Hunter System API"}

# Include router
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
