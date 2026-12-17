"""Local hand-off for a customer reviewing an immutable quote on the same device."""

import json
import sqlite3

import engine
from fastapi import HTTPException
from fastapi.responses import HTMLResponse


def routes(app):
    @app.get("/review")
    def page():
        return HTMLResponse("""<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><title>Review your estimate</title>
  <main style="font:17px system-ui;max-width:580px;margin:5vh auto"><h1>Review your estimate</h1><pre style="white-space:pre-wrap"></pre>
  <label>Your name <input></label> <button disabled>Accept this exact quote</button><p></p></main>
  <script>async function act(sign){const btn=document.querySelector('button');btn.disabled=true;const r=await fetch('/signature',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({secret:location.hash.slice(1),name:sign?document.querySelector('input').value.trim():'',sign})});let data=await r.json();document.querySelector('p').textContent=data.detail||data.state;document.querySelector('pre').textContent=data.text||'';btn.disabled=data.state!=='Draft'}document.querySelector('button').onclick=()=>{if(document.querySelector('input').value.trim())act(true)};act(false)</script>""")

    @app.post("/signature")
    def sign(req: dict):
        with sqlite3.connect("desk.sqlite") as c:
            row = c.execute(
                "SELECT q.payload,q.id FROM quotes q JOIN approvals a ON q.id=a.quote WHERE a.secret=?",
                (req.get("secret", ""),),
            ).fetchone()
            if not row:
                raise HTTPException(404, "Estimate unavailable.")
            payload, ident = row
        d = json.loads(payload)
        try:
            if req.get("sign"):
                d.update(
                    _action="approve",
                    _token=ident,
                    _signature=str(req.get("name", "")).strip()[:120],
                )
                if not d["_signature"]:
                    raise ValueError("Name required")
            r = engine.run(d)
            return {
                "state": r["summary"].split(" · ")[-1],
                "text": r["files"]["statement.txt"],
            }
        except ValueError as ex:
            raise HTTPException(422, str(ex)) from ex
