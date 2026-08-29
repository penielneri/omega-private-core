from __future__ import annotations
from datetime import datetime, timezone
from contextlib import closing
import json
from typing import Any

from .persistence import SQLiteStore

class PersistentRegistry:
    def __init__(self, store: SQLiteStore, name: str): self.store=store; self.name=name
    def register(self, item_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        data=dict(payload); status=str(data.pop("status", "DEFINED")); now=datetime.now(timezone.utc).isoformat()
        with self.store.transaction() as conn:
            conn.execute("INSERT INTO registry_items(registry_name,item_id,status,payload_json,updated_at) VALUES(?,?,?,?,?) ON CONFLICT(registry_name,item_id) DO UPDATE SET status=excluded.status,payload_json=excluded.payload_json,updated_at=excluded.updated_at", (self.name,item_id,status,json.dumps(data,ensure_ascii=False),now))
        return self.get(item_id)
    def get(self, item_id: str) -> dict[str, Any]:
        with closing(self.store.connect()) as conn: row=conn.execute("SELECT * FROM registry_items WHERE registry_name=? AND item_id=?",(self.name,item_id)).fetchone()
        if row is None: raise KeyError(item_id)
        out=json.loads(row["payload_json"]); out.update({"item_id":row["item_id"],"status":row["status"],"updated_at":row["updated_at"]}); return out
    def list(self) -> list[dict[str, Any]]:
        with closing(self.store.connect()) as conn: ids=[r["item_id"] for r in conn.execute("SELECT item_id FROM registry_items WHERE registry_name=? ORDER BY item_id",(self.name,)).fetchall()]
        return [self.get(i) for i in ids]
    def update(self, item_id: str, patch: dict[str, Any]) -> dict[str, Any]:
        current=self.get(item_id); status=str(patch.get("status",current["status"])); current.pop("item_id",None); current.pop("status",None); current.pop("updated_at",None); current.update({k:v for k,v in patch.items() if k!="status"}); return self.register(item_id,{**current,"status":status})
    def disable(self, item_id: str) -> dict[str, Any]: return self.update(item_id,{"status":"DISABLED"})
    def health(self) -> dict[str, Any]:
        return {"registry":self.name,"status":"HEALTHY","registered":len(self.list()),"enabled":sum(x["status"]!="DISABLED" for x in self.list())}
