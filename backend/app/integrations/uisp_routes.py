"""Private operator enrollment; no public gateway or implicit activation."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError
from app.core.database import get_db
from app.api.deps import require_admin, require_operator
from app.models.entities import User
from app.integrations import uisp_servers as service
from app.integrations.read_only import IntegrationFailure

router=APIRouter(prefix='/api/integrations/uisp/servers',tags=['private-uisp'])

def invoke(db,fn):
    try:return fn()
    except PermissionError:
        db.rollback();raise HTTPException(403,'Active administrator required') from None
    except LookupError:
        db.rollback();raise HTTPException(404,'UISP server not found') from None
    except IntegrationFailure as exc:
        db.rollback();raise HTTPException(409 if exc.code in {'disabled','rate_limited','overlap_skipped'} else 502,exc.code) from None
    except ValueError as exc:
        db.rollback();raise HTTPException(400,str(exc)[:300]) from None
    except SQLAlchemyError:
        db.rollback();raise HTTPException(503,'UISP configuration storage unavailable; retained configuration is unchanged') from None
    except OSError:
        db.rollback();raise HTTPException(503,'Private integration storage unavailable; review configured key custody') from None

@router.get('')
def servers(db:Session=Depends(get_db),_=Depends(require_admin)):
    return invoke(db,lambda:service.list_servers(db))

@router.put('/{server_id}')
def configure(server_id:str,body:service.ServerInput,db:Session=Depends(get_db),actor:User=Depends(require_admin)):
    return invoke(db,lambda:service.configure(db,server_id,body,actor))

@router.put('/{server_id}/credentials')
def credentials(server_id:str,body:service.TokenInput,db:Session=Depends(get_db),actor:User=Depends(require_admin)):
    return invoke(db,lambda:service.store_token(db,server_id,body,actor))

@router.post('/{server_id}/authorize')
def authorize(server_id:str,body:service.ApprovalInput,db:Session=Depends(get_db),actor:User=Depends(require_admin)):
    return invoke(db,lambda:service.approve(db,server_id,body,actor))

@router.post('/{server_id}/revoke')
def revoke(server_id:str,db:Session=Depends(get_db),actor:User=Depends(require_admin)):
    return invoke(db,lambda:service.revoke(db,server_id,actor))

@router.post('/{server_id}/sync')
def collect(server_id:str,db:Session=Depends(get_db),_=Depends(require_operator)):
    return invoke(db,lambda:service.sync_server(db,server_id))
