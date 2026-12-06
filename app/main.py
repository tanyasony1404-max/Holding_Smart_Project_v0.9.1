from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from pydantic import BaseModel, Field

from .database import connect, initialize
from .domain import Contract, DomainError, transition
from .workflow import router as workflow_router, initialize_workflow
from .commercial import router as commercial_router, initialize_commercial
from .auth import router as auth_router, initialize_auth, current_actor_optional, authorize_company, auth_required


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize()
    initialize_workflow()
    initialize_commercial()
    initialize_auth()
    yield


app = FastAPI(
    title="Holding Smart — Contracts & Commercial Affairs",
    version="0.1.0",
    description="نسخه آغازین API سامانه یکپارچه قراردادها و امور بازرگانی هلدینگ",
    lifespan=lifespan,
)


app.include_router(workflow_router)
app.include_router(commercial_router)
app.include_router(auth_router)
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")


@app.get("/", include_in_schema=False)
def dashboard():
    return FileResponse(Path(__file__).parent / "static" / "index.html")


class ContractCreate(BaseModel):
    company_id: str = Field(min_length=1, max_length=80)
    contract_number: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=300)


class ContractOut(BaseModel):
    id: int
    company_id: str
    contract_number: str
    title: str
    status: str
    current_version: int
    approved_version: int | None


@app.get("/health")
def health():
    return {"status": "ok", "service": "holding-smart-api", "auth_required": auth_required()}


@app.post("/api/contracts", response_model=ContractOut, status_code=201)
def create_contract(payload: ContractCreate, actor: dict | None = Depends(current_actor_optional)):
    try:
        with connect() as db:
            authorize_company(db, actor, payload.company_id, "specialist")
            cursor = db.execute(
                "INSERT INTO contracts(company_id, contract_number, title) VALUES(?,?,?)",
                (payload.company_id, payload.contract_number, payload.title),
            )
            db.execute(
                """INSERT INTO contract_versions(contract_id,version_number,title_snapshot,body_snapshot,created_by)
                   VALUES(?,?,?,?,?)""",
                (cursor.lastrowid, 1, payload.title, "", actor["email"] if actor else "system-bootstrap"),
            )
            row = db.execute("SELECT * FROM contracts WHERE id=?", (cursor.lastrowid,)).fetchone()
            return dict(row)
    except Exception as exc:
        if "UNIQUE constraint failed" in str(exc):
            raise HTTPException(409, "شماره قرارداد در این شرکت تکراری است") from exc
        raise


@app.get("/api/contracts", response_model=list[ContractOut])
def list_contracts(company_id: str = Query(min_length=1, max_length=80), actor: dict | None = Depends(current_actor_optional)):
    with connect() as db:
        authorize_company(db, actor, company_id, "user")
        rows = db.execute(
            "SELECT * FROM contracts WHERE company_id=? ORDER BY id DESC", (company_id,)
        ).fetchall()
        return [dict(row) for row in rows]


@app.post("/api/contracts/{contract_id}/transition", response_model=ContractOut)
def change_contract_status(contract_id: int, target: str = Query(pattern="^(draft|review|approved|archived)$"), actor: dict | None = Depends(current_actor_optional)):
    with connect() as db:
        row = db.execute("SELECT * FROM contracts WHERE id=?", (contract_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "قرارداد یافت نشد")
        required_role = "manager" if target in ("approved", "archived") else "specialist"
        authorize_company(db, actor, row["company_id"], required_role)
        contract = Contract(**dict(row))
        try:
            status, approved_version = transition(contract, target)
        except DomainError as exc:
            raise HTTPException(409, str(exc)) from exc
        db.execute(
            "UPDATE contracts SET status=?, approved_version=? WHERE id=?",
            (status, approved_version, contract_id),
        )
        updated = db.execute("SELECT * FROM contracts WHERE id=?", (contract_id,)).fetchone()
        return dict(updated)
