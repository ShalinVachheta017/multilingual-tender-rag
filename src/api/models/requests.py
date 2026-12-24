"""Request models for API endpoints."""

from pydantic import BaseModel, Field
from typing import Literal


class SearchRequest(BaseModel):
    """Request model for search endpoint."""
    
    query: str = Field(
        ...,
        min_length=1,
        max_length=500,
        description="Search query text",
        example="IT-Projekte"
    )
    
    top_k: int = Field(
        default=5,
        ge=1,
        le=20,
        description="Number of results to return"
    )
    
    search_mode: Literal["hybrid", "dense", "bm25"] = Field(
        default="hybrid",
        description="Search mode: hybrid (recommended), dense, or bm25"
    )
    
    class Config:
        json_schema_extra = {
            "example": {
                "query": "IT-Projekte",
                "top_k": 5,
                "search_mode": "hybrid"
            }
        }


class ChatRequest(BaseModel):
    """Request model for chat endpoint."""
    
    query: str = Field(
        ...,
        min_length=1,
        max_length=1000,
        description="User question",
        example="Was sind die Anforderungen für IT-Projekte?"
    )
    
    top_k: int = Field(
        default=5,
        ge=1,
        le=20,
        description="Number of documents to retrieve"
    )
    
    scope: Literal["library", "uploads", "all"] = Field(
        default="library",
        description="Where to search: the tender library, the documents you uploaded, or both"
    )

    use_cache: bool = Field(
        default=True,
        description="Serve an identical earlier answer from the cache (the cache key includes the index version and settings)"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "query": "Was sind die Anforderungen für IT-Projekte?",
                "top_k": 5,
                "scope": "library"
            }
        }
