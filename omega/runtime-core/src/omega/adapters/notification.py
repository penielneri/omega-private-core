from __future__ import annotations
from contextlib import closing
from datetime import datetime, timezone
import hashlib, os
from typing import Any
from ..errors import PermissionError
from ..ids import new_id
from ..safety import ActionRequest, AuthorityStatus, RequesterKind, Reversibility, RiskLevel
from .contracts import NotificationAdapter

class LocalNotificationAdapter(NotificationAdapter):
    adapter_id="notification.local-outbox"
    def __init__(self,runtime): self.runtime=runtime
    def initialize(self): return {"status":"READY","adapter_id":self.adapter_id}
    def capabilities(self): return ["queue","status","mark_sending","mark_delivered","mark_failed","idempotency"]
    def _key(self,run_id,event_type,channel): return hashlib.sha256(f"{run_id}|{event_type}|{channel}".encode()).hexdigest()
    def queue(self,*,run_id: str,event_type: str,channel: str,content: str):
        self.runtime.guard_action(ActionRequest(
            action="notification.queue",
            requester="omega.notification",
            requester_kind=RequesterKind.SYSTEM,
            authority_status=AuthorityStatus.AUTHORIZED,
            delegated_authority=True,
            authority_scope=("notification.queue",),
            risk_level=RiskLevel.R1,
            reversibility=Reversibility.REVERSIBLE,
        ))
        now=datetime.now(timezone.utc).isoformat(); key=self._key(run_id,event_type,channel); nid=new_id("notification")
        with self.runtime.db.transaction() as conn:
            conn.execute("INSERT OR IGNORE INTO notifications(notification_id,dedupe_key,run_id,event_type,channel,content,state,created_at,updated_at) VALUES(?,?,?,?,?,?,?, ?,?)",(nid,key,run_id,event_type,channel,content,"QUEUED",now,now))
            row=conn.execute("SELECT * FROM notifications WHERE dedupe_key=?",(key,)).fetchone()
        return dict(row)
    def status(self):
        with closing(self.runtime.db.connect()) as conn: rows=conn.execute("SELECT state,COUNT(*) AS n FROM notifications GROUP BY state").fetchall()
        counts={r["state"].lower():r["n"] for r in rows}; return {"status":"HEALTHY","adapter_id":self.adapter_id,"queued":counts.get("queued",0),"states":counts}
    def _mark(self,nid,state,error=None):
        with self.runtime.db.transaction() as conn: conn.execute("UPDATE notifications SET state=?,attempts=attempts+?,updated_at=?,last_error=? WHERE notification_id=?",(state,1 if state in {"SENDING","FAILED","RETRYING"} else 0,datetime.now(timezone.utc).isoformat(),error,nid))
        return {"notification_id":nid,"state":state}
    def mark_sending(self,nid): return self._mark(nid,"SENDING")
    def mark_delivered(self,nid): return self._mark(nid,"DELIVERED")
    def mark_failed(self,nid,error): return self._mark(nid,"FAILED",error)
    def health(self): return self.status()

class TelegramNotificationAdapter(NotificationAdapter):
    adapter_id="notification.telegram"
    def __init__(self,runtime): self.runtime=runtime
    def initialize(self): return {"status":self.health()["status"],"adapter_id":self.adapter_id}
    def capabilities(self): return ["send","retry","dead_letter","external_write"]
    def health(self): return {"status":"BLOCKED_EXTERNAL","adapter_id":self.adapter_id,"reason":"No verified target/provider message ID and external messaging is fail-closed in this local run","configured_target":bool(os.environ.get("TELEGRAM_HOME_CHANNEL"))}
    def execute(self,**kwargs): raise PermissionError("Telegram external send is blocked until target and authorization are verified")
    def status(self): return self.health()
