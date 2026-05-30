from fastapi import APIRouter
from pydantic import BaseModel
from server.deps import database

router = APIRouter()


class NewsWindow(BaseModel):
    title: str
    starts_at: str
    ends_at: str


@router.get("/news")
def list_news():
    return [dict(row) for row in database.list_news_windows()]


@router.post("/news")
def add_news(body: NewsWindow):
    database.add_news_window(body.title, body.starts_at, body.ends_at)
    return {"ok": True}


@router.delete("/news/{news_id}")
def delete_news(news_id: int):
    database.delete_news_window(news_id)
    return {"ok": True}
