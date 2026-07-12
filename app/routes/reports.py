from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session 
from models.db import get_db
from tasks import *
from models.tables import ReportSection, Report


router = APIRouter()

class ReportRequest(BaseModel):
    username : str


@router.post("/reports")
def create_report(payload:ReportRequest, db:Session = Depends(get_db)):
    new_report = Report(github_username= payload.username, status='pending')
    db.add(new_report)
    db.commit()
    db.refresh(new_report)
    report_id = new_report.id
    fetch_profile.delay(report_id, payload.username)
    fetch_repos.delay(report_id, payload.username)
    fetch_activity.delay(report_id, payload.username)
    fetch_contributor_stats.delay(report_id, payload.username)
    return {"report_id":new_report.id}


@router.get("/reports/{report_id}")
def get_report(report_id:int, db:Session=Depends(get_db)):
    report = db.query(Report).filter(Report.id == report_id).first()
    total_section = 4
    completed = db.query(ReportSection).filter(
        ReportSection.report_id == report_id,
        ReportSection.status == "success"
    ).count()
    print('count', completed)
    status = "complete" if completed == total_section else "in_progress"
    return {
        "report_id": report_id,
        "username": report.github_username,
        "status": status,
        "sections_complete": completed,
        "total_sections": total_section,
    }


@router.get("/reports/{report_id}/full")
def get_full_report(report_id:int,db:Session=Depends(get_db)):
    report = db.query(Report).filter(
        Report.id==report_id
    ).first()
    if not report:
        return {"error":"report not found"}
    sections = db.query(ReportSection).filter(
        ReportSection.report_id==report_id
    )

    sections_dict = {
        s.section_name:{
            "status":s.status,
            "data":s.data
        }
        for s in sections
    }

    return {
        "report_id":report_id,
        "username": report.github_username,
        "created_at":report.created_at,
        "sections":sections_dict
    }