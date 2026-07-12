from sqlalchemy import Column, Integer, String, JSON, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.sql import func
from models.db import Base


class Report(Base):
    __tablename__ = 'reports'

    id = Column(Integer, primary_key=True, index= True)
    github_username = Column(String, nullable = False)
    status = Column(String, default = 'pending')
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class ReportSection(Base):
    __tablename__ = 'report_sections'

    id = Column(Integer, primary_key=True, index=True)
    report_id = Column(Integer, ForeignKey("reports.id"), nullable=False)
    section_name = Column(String, nullable=False)
    data = Column(JSON, nullable = True)
    status = Column(String, default = "pending")


    _table_agrs_ = (
        UniqueConstraint("report_id","section_name",name='uq_report_section')
    )



class DLQ(Base):
    __tablename__ = 'dlq'
    id = Column(Integer, primary_key=True, index=True)
    report_id = Column(Integer, nullable=False)
    section_name = Column(String, nullable=False)
    error = Column(String, nullable=True)
    failed_at = Column(DateTime(timezone=True), server_default=func.now())