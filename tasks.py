import requests
from celery_app import app
from models.db import SessionLocal
from models.tables import ReportSection
from models.tables import DLQ
from datetime import datetime, timedelta

class RateLimitException(Exception):
    pass

def upsert_section(db, report_id, section_name, data, status):
    section = db.query(ReportSection).filter(
        ReportSection.report_id == report_id,
        ReportSection.section_name == section_name
    ).first()
    if section:
        section.data = data
        section.status = status
    else:
        section = ReportSection(report_id=report_id,section_name=section_name, data=data, status=status)
        db.add(section)
    db.commit()

@app.task
def fetch_profile(report_id, username):
    db = SessionLocal()
    try:
        resp = requests.get(f"https://api.github.com/users/{username}",timeout=20)
        resp.raise_for_status()
        data = resp.json()
        print(data)
        profile_data = {
            "name":data.get('name'),
            "bio ": data.get('bio'),
            "follower ": data.get("followers"),
            "following ": data.get('following'),
            "public_repos ": data.get('public_repos')
        }
        upsert_section(db,report_id,"profile",profile_data, "success")
    except Exception as e:
        upsert_section(db,report_id, "profile",{"error":str(e)},"failed")

@app.task
def fetch_repos(report_id, username):
    db = SessionLocal()
    try:
        resp = requests.get(f"https://api.github.com/users/{username}/repos", 
                             params={"per_page": 100}, timeout=10)
        resp.raise_for_status()
        repos = resp.json()

        repos_sorted = sorted(repos, key = lambda r: r.get('stargazers_count',0), reverse=True)

        top_repos = [
            {
                "name": r["name"],
                "stars": r.get("stargazers_count", 0),
                "language": r.get("language"),
                "url": r.get("html_url"),
            }
            for r in repos_sorted[:5]  # top 5 by stars
        ]

        total_stars = sum(r.get("stargazers_count",0) for r in repos)
        languages = list({r.get("language") for r in repos if r.get("language")})

        repos_data = {
            "total_repos": len(repos),
            "total_stars": total_stars,
            "languages_used": languages,
            "top_repos": top_repos,
        }
        upsert_section(db, report_id, "repos", repos_data, "success")
    except Exception as e:
        upsert_section(db, report_id, "repos", {"error": str(e)}, "failed")
    finally:
        db.close()

@app.task
def fetch_activity(report_id, username):
    db = SessionLocal()
    try:
        resp = requests.get(f"https://api.github.com/users/{username}/events/public", timeout=10)
        resp.raise_for_status()
        events = resp.json()

        # count event types
        event_counts = {}
        for e in events:
            etype = e.get("type", "Unknown")
            event_counts[etype] = event_counts.get(etype, 0) + 1

        activity_data = {
            "total_recent_events": len(events),
            "event_breakdown": event_counts,
        }
        upsert_section(db, report_id, "activity", activity_data, "success")
    except Exception as e:
        upsert_section(db, report_id, "activity", {"error": str(e)}, "failed")
    finally:
        db.close()


@app.task(bind=True, max_retries=5)
def fetch_contributor_stats(self,report_id,username):
    db = SessionLocal()
    try:
        resp = requests.get(f"https://api.github.com/users/{username}/repos",params={"per_page": 100}, timeout=10)
        resp.raise_for_status()
        repos =resp.json()

        contributor_data = {}
        for r in repos[:10]:
            repo_name = r["name"]
            c_resp = requests.get(f"https://api.github.com/repos/{username}/{repo_name}/contributors",
                timeout=10)
            
            if c_resp.status_code==403 and c_resp.headers.get("X-RateLimit-Remaining")=="0":
                raise RateLimitException(f"rate limited on {repo_name}")

            c_resp.raise_for_status()
            contributor = c_resp.json()
            contributor_data[repo_name] = len(contributor) if isinstance(contributor,list) else 0

        upsert_section(db,report_id,"contributor_stats",contributor_data,"success")
    except RateLimitException as re:
        db.close()
        try:
            raise self.retry(exc=re, countdown=2** self.request.retries)
        except self.MaxRetriesExceededError:
            db2 = SessionLocal()
            dlq_entry = DLQ(report_id=report_id, section_name="contributor_stats",error = str(re))
            db2.add(dlq_entry)
            db2.commit()
            db2.close()
            db3 = SessionLocal()
            upsert_section(db3, report_id, "contributor_stats",{"error":"rate limited, move to DLQ"}, "failed")
            db3.close()
    except Exception as e:
        upsert_section(db,report_id, "contributor_stats",{"error":str(e)}, "failed")
    finally:
        db.close()
        


@app.task()
def sweep_struck_reports():
    db = SessionLocal()
    try:
        dlq_entries =db.query(DLQ).all()
        if dlq_entries:
            print(f"[BEAT SWEEP] {len(dlq_entries)} entries sitting in DLQ")
            for entry in dlq_entries:
                print(f" - report_id={entry.report_id}, section = {entry.section_name}, error = {entry.error}")

        else:
            print("[BEAT SWEEP] DQL is clean")
    finally:
        db.close()

