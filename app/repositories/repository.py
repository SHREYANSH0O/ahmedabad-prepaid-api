from sqlalchemy import select, func
from sqlalchemy.orm import Session

class Repository:
    def __init__(self, db: Session, model): self.db, self.model = db, model
    def get(self, ident: int): return self.db.get(self.model, ident)
    def page(self, limit=50, offset=0, *filters):
        q = select(self.model).where(*filters)
        total = self.db.scalar(select(func.count()).select_from(q.subquery())) or 0
        return self.db.scalars(q.order_by(self.model.id).limit(limit).offset(offset)).all(), total
    def add(self, obj): self.db.add(obj); self.db.commit(); self.db.refresh(obj); return obj
    def delete(self, obj): self.db.delete(obj); self.db.commit()
