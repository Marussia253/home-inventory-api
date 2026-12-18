import os
import sqlite3
from contextlib import closing
from datetime import date, datetime, timezone
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Path
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

app = FastAPI(title="Домашние запасы", version="1.0.0",
              servers=[{"url": "http://localhost:8000"}, {"url": "http://127.0.0.1:8000"}])
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://marussia253.github.io"] + [
        f"http://{host}:{port}" for host in ("localhost", "127.0.0.1")
        for port in (5173, 4173)
    ],
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
    allow_headers=["Content-Type"],
)

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Amount = Annotated[float, Field(strict=True, ge=0, le=1_000_000, multiple_of=0.001)]
Key = Annotated[int, Path(gt=0, le=2**63-1)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Text
    category: Text
    unit: Text
    quantity: Amount
    minimum: Amount
    expiry: date | None = None

    @field_validator("expiry", mode="before")
    @classmethod
    def calendar_date(cls, value):
        if value is not None and not isinstance(value, date):
            if not isinstance(value, str) or len(value) != 10:
                raise ValueError("Ожидается дата ГГГГ-ММ-ДД")
            return date.fromisoformat(value)
        return value

    def values_sql(self):
        return (self.name, self.category, self.unit, round(self.quantity*1000),
                round(self.minimum*1000), self.expiry.isoformat() if self.expiry else None)


class Change(BaseModel):
    delta: float = Field(strict=True, ge=-1_000_000, le=1_000_000, multiple_of=0.001)


class Product(Input):
    id: int
    low: bool
    expired: bool
    soon: bool
    needed: float


class Stats(BaseModel):
    total: int
    low: int
    expired: int
    soon: int


class Inventory(BaseModel):
    items: list[Product]
    shopping: list[Product]
    stats: Stats


def database():
    with closing(sqlite3.connect(os.getenv("DB_PATH", "inventory.db"), check_same_thread=False)) as db:
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE IF NOT EXISTS products(
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
            category TEXT NOT NULL, unit TEXT NOT NULL,
            quantity INTEGER NOT NULL CHECK(quantity BETWEEN 0 AND 1000000000),
            minimum INTEGER NOT NULL, expiry TEXT)""")
        yield db


def today():
    return datetime.now(timezone.utc).date()


DB = Annotated[sqlite3.Connection, Depends(database)]
Day = Annotated[date, Depends(today)]


def describe(row, day):
    if row is None:
        raise HTTPException(404, "Продукт не найден")
    data = dict(row)
    for key in ("quantity", "minimum"):
        data[key] /= 1000
    days = (date.fromisoformat(row["expiry"]) - day).days if row["expiry"] else None
    gap = row["minimum"] - row["quantity"]
    return Product(**data, low=gap > 0, needed=max(0, gap)/1000,
                   expired=days is not None and days < 0,
                   soon=days is not None and 0 <= days <= 3)


@app.get("/products", summary="Запасы, покупки и статистика")
def inventory(db: DB, day: Day) -> Inventory:
    items = [describe(row, day) for row in db.execute("SELECT * FROM products ORDER BY id DESC")]
    shopping = [p for p in items if p.low]
    return Inventory(items=items, shopping=shopping, stats=Stats(
        total=len(items), low=len(shopping), expired=sum(p.expired for p in items),
        soon=sum(p.soon for p in items)))


@app.get("/products/{id}", summary="Найти продукт")
def get_product(id: Key, db: DB, day: Day) -> Product:
    return describe(db.execute("SELECT * FROM products WHERE id=?", (id,)).fetchone(), day)


@app.post("/products", status_code=201, summary="Добавить продукт")
def create(item: Input, db: DB, day: Day) -> Product:
    with db:
        key = db.execute("INSERT INTO products VALUES(NULL,?,?,?,?,?,?)", item.values_sql()).lastrowid
        return get_product(key, db, day)


@app.put("/products/{id}", summary="Изменить продукт")
def replace(id: Key, item: Input, db: DB, day: Day) -> Product:
    with db:
        db.execute("""UPDATE products SET name=?,category=?,unit=?,quantity=?,minimum=?,expiry=?
                      WHERE id=?""", (*item.values_sql(), id))
        return get_product(id, db, day)


@app.patch("/products/{id}/quantity", summary="Прибавить или вычесть количество")
def adjust(id: Key, change: Change, db: DB, day: Day) -> Product:
    try:
        with db:
            db.execute("UPDATE products SET quantity=quantity+? WHERE id=?",
                       (round(change.delta*1000), id))
            return get_product(id, db, day)
    except sqlite3.IntegrityError:
        raise HTTPException(422, "Остаток должен быть от 0 до 1 000 000") from None


@app.delete("/products/{id}", status_code=204, summary="Удалить продукт")
def remove(id: Key, db: DB):
    with db:
        if not db.execute("DELETE FROM products WHERE id=?", (id,)).rowcount:
            raise HTTPException(404, "Продукт не найден")
