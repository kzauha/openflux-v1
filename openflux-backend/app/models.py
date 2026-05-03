from typing import Optional, List
from datetime import datetime
from sqlmodel import SQLModel, Field, Relationship
import uuid

# --- Shared Properties ---
class UserBase(SQLModel):
    clerk_id: str = Field(index=True, unique=True)
    email: str
    tier: str = Field(default="free")

class ChatBase(SQLModel):
    title: str

class MessageBase(SQLModel):
    role: str # "user" or "assistant"
    content: str
    config_json: Optional[str] = None # Stores the JSON if AI generated one

class StrategyBase(SQLModel):
    name: str
    symbol: str
    timeframe: str
    status: str = Field(default="PENDING")  # PENDING, RUNNING, COMPLETED, FAILED

# --- Database Tables ---

class User(UserBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    
    chats: List["Chat"] = Relationship(back_populates="user")
    strategies: List["Strategy"] = Relationship(back_populates="user")

class Chat(ChatBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id")
    created_at: datetime = Field(default_factory=datetime.utcnow)
    
    user: User = Relationship(back_populates="chats")
    strategies: List["Strategy"] = Relationship(back_populates="chat")
    messages: List["Message"] = Relationship(back_populates="chat") # <--- Added this

class Message(MessageBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    chat_id: int = Field(foreign_key="chat.id")
    created_at: datetime = Field(default_factory=datetime.utcnow)
    
    chat: Chat = Relationship(back_populates="messages")

class Strategy(StrategyBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    
    # Relationships
    user_id: int = Field(foreign_key="user.id")
    chat_id: int = Field(foreign_key="chat.id")
    
    # The Magic Link to the File System
    pipeline_run_id: str = Field(index=True) 
    
    # Metadata
    config_json: str  # Stored as JSON string
    metrics_json: Optional[str] = None # Quick summary stats
    
    created_at: datetime = Field(default_factory=datetime.utcnow)
    completed_at: Optional[datetime] = None

    user: User = Relationship(back_populates="strategies")
    chat: Chat = Relationship(back_populates="strategies")