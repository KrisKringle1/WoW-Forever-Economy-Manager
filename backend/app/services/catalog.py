"""Catalog taxonomy helpers for WoW item classes/subclasses and profession indexing."""

from dataclasses import dataclass
from typing import Literal

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.models import Recipe


@dataclass(frozen=True)
class ItemCategory:
    slug: str
    label: str
    item_class: int
    item_subclass: int | None = None


ITEM_CATEGORIES: tuple[ItemCategory, ...] = (
    ItemCategory("herb", "Herbs", 7, 9),
    ItemCategory("meat_fish", "Meat & Fish", 7, 8),
    ItemCategory("metal_stone", "Metal & Stone", 7, 7),
    ItemCategory("leather", "Leather", 7, 6),
    ItemCategory("cloth", "Cloth", 7, 5),
    ItemCategory("elemental", "Elemental", 7, 10),
    ItemCategory("enchanting", "Enchanting Mats", 7, 12),
    ItemCategory("trade_goods", "Trade Goods (All)", 7, None),
    ItemCategory("consumable", "Consumables", 0, None),
    ItemCategory("reagent", "Reagents", 5, None),
    ItemCategory("gem", "Gems", 3, None),
    ItemCategory("recipe", "Recipes", 9, None),
    ItemCategory("weapon", "Weapons", 2, None),
    ItemCategory("armor", "Armor", 4, None),
    ItemCategory("container", "Containers", 1, None),
)

_BY_SLUG: dict[str, ItemCategory] = {c.slug: c for c in ITEM_CATEGORIES}
_BY_CLASS_SUB: dict[tuple[int, int], ItemCategory] = {
    (c.item_class, c.item_subclass): c for c in ITEM_CATEGORIES if c.item_subclass is not None
}
_BY_CLASS: dict[int, ItemCategory] = {
    c.item_class: c for c in ITEM_CATEGORIES if c.item_subclass is None
}


def get_category(slug: str) -> ItemCategory | None:
    return _BY_SLUG.get(slug.strip().lower())


def category_label_for_item(item_class: int, item_subclass: int) -> str:
    exact = _BY_CLASS_SUB.get((item_class, item_subclass))
    if exact:
        return exact.label
    parent = _BY_CLASS.get(item_class)
    return parent.label if parent else "Other"


def category_predicate(item_model, slug: str):
    cat = get_category(slug)
    if cat is None:
        return None
    if cat.item_subclass is not None:
        return and_(
            item_model.item_class == cat.item_class,
            item_model.item_subclass == cat.item_subclass,
        )
    return item_model.item_class == cat.item_class


def list_categories() -> list[dict]:
    return [
        {
            "slug": c.slug,
            "label": c.label,
            "item_class": c.item_class,
            "item_subclass": c.item_subclass,
        }
        for c in ITEM_CATEGORIES
    ]


def list_professions(db: Session) -> list[str]:
    rows = db.scalars(select(Recipe.profession).distinct().order_by(Recipe.profession)).all()
    return [r for r in rows if r]


def profession_item_ids(
    db: Session,
    profession: str,
    role: Literal["all", "output", "reagent"] = "all",
) -> set[int]:
    recipes = db.scalars(select(Recipe).where(Recipe.profession == profession.lower())).all()
    ids: set[int] = set()
    for rec in recipes:
        if role in ("all", "output") and rec.product_item_id:
            ids.add(rec.product_item_id)
        if role in ("all", "reagent") and rec.reagents:
            for pair in rec.reagents:
                if pair and len(pair) >= 1:
                    ids.add(int(pair[0]))
    return ids


def item_professions_map(db: Session, item_ids: list[int]) -> dict[int, list[str]]:
    if not item_ids:
        return {}
    target = set(item_ids)
    mapping: dict[int, set[str]] = {}
    for rec in db.scalars(select(Recipe)).all():
        if rec.product_item_id and rec.product_item_id in target:
            mapping.setdefault(rec.product_item_id, set()).add(rec.profession)
        for pair in rec.reagents or []:
            if pair and len(pair) >= 1 and int(pair[0]) in target:
                mapping.setdefault(int(pair[0]), set()).add(rec.profession)
    return {k: sorted(v) for k, v in mapping.items()}
