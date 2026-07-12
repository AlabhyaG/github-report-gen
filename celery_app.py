from celery import Celery
from celery.schedules import crontab

app = Celery(
    'github_report_gen',
    broker = 'redis://localhost:6379/0',
    backend = 'redis://localhost:6379/1' # since redis provides us with 16 different db so we can use them    
)


app.conf.update(
    task_serialization = 'json',
    result_serlization = 'json',
    accept_content = ['json']
)



app.conf.beat_schedule = {
    'sweep_dlq_every_minute' : {
    'task':'tasks.sweep_struck_reports',
    'schedule':60.0
    }
}