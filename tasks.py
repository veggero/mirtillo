from datetime import datetime, timedelta
from math import inf, log, exp
from random import choice, random

MIN_DATE = datetime(2020, 1, 1)

#TODO tracking: expected duration vs duration, energy through day,
# probability of accepting, average task creation to completion.

RECURRENCE_MAP = {
    "Now and then": timedelta(0),
    "Day": timedelta(days=1),
    "Few days": timedelta(days=3),
    "Week": timedelta(days=7)
}

def add_recurrence(dt, recurrence):
    if not dt or not recurrence: return dt
    if recurrence in RECURRENCE_MAP:
        return dt + RECURRENCE_MAP[recurrence]

    y, m, d = dt.year, dt.month, dt.day
    if recurrence == "Month":
        m += 1
        if m > 12: m = 1; y += 1
    elif recurrence == "Year":
        y += 1

    is_leap = (y % 4 == 0 and y % 100 != 0) or (y % 400 == 0)
    max_days = [0, 31, 29 if is_leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m]
    return dt.replace(year=y, month=m, day=min(d, max_days))

class FatigueLevel:
    RELAXING = 0
    LOW_EFFORT = 1
    NEUTRAL = 2
    HIGH_EFFORT = 4

class UserEnergy:
    SICK = 0
    GET_BY = 1
    OKAY = 2
    FULL_ENERGY = 3

class ImportanceLevel:
    RECREATIONAL = 1
    NICE_TO_HAVE = 2
    NORMAL = 3
    IMPORTANT = 4
    VITAL = 5

class Values:
    importance_multiple = 30
    importance_scores = {
        ImportanceLevel.RECREATIONAL: 0,
        ImportanceLevel.NICE_TO_HAVE: importance_multiple,
        ImportanceLevel.NORMAL: importance_multiple * 2,
        ImportanceLevel.IMPORTANT: importance_multiple * 4,
        ImportanceLevel.VITAL: importance_multiple * 8
    }
    lower_fatigue = {
        FatigueLevel.RELAXING: FatigueLevel.RELAXING,
        FatigueLevel.LOW_EFFORT: FatigueLevel.RELAXING,
        FatigueLevel.NEUTRAL: FatigueLevel.LOW_EFFORT,
        FatigueLevel.HIGH_EFFORT: FatigueLevel.NEUTRAL
    }
    fatigue_given_energy = {
        UserEnergy.SICK: FatigueLevel.RELAXING,
        UserEnergy.GET_BY: FatigueLevel.LOW_EFFORT,
        UserEnergy.OKAY: FatigueLevel.NEUTRAL,
        UserEnergy.FULL_ENERGY: FatigueLevel.HIGH_EFFORT
    }
    daily_falloff = 1
    hourly_fatigue_falloff = 0.5
    deadline_malus = importance_multiple * 8
    best_by_malus = importance_multiple
    eod_bonus = 25

class Wait:

    def __init__(self, duration):
        self.duration = duration
        self.name, self.fatigue = '---', FatigueLevel.RELAXING
        self.score = 0

    def __eq__(self, other):
        return (self.duration, self.name, self.fatigue, self.score) == (other.duration, other.name, other.fatigue, other.score)

    def __hash__(self):
        return hash((self.duration, self.name,
                     self.fatigue, self.score))

# TODO I *really* need travel before/after times here!
class Event:

    def __init__(self, name, fatigue, start, duration, repeats=0, recurrence="Day", score=0):
        self.name, self.fatigue, self.start = name, fatigue, start
        self.duration, self.score = duration, score
        self.repeats, self.recurrence = repeats, recurrence

    def spawns_when_done(self, date: datetime) -> "Task":
        if self.repeats < 2: return None
        return Event(
            self.name,
            self.fatigue,
            add_recurrence(self.start, self.recurrence),
            self.duration,
            self.repeats-1,
            self.recurrence,
            self.score
        )

    def save(self):
        return {
            "name": self.name,
            "fatigue": int(self.fatigue),
            "start": self.start.isoformat(),
            "duration": self.duration.total_seconds(),
            "repeats": self.repeats if self.repeats < inf else 9999,
            "recurrence": self.recurrence,
            "score": self.score
        }

    @classmethod
    def load(self, data):
        return Event(
            data["name"], data["fatigue"], datetime.fromisoformat(data["start"]),
            timedelta(seconds=data["duration"]),
            data["repeats"] if data["repeats"] < 9999 else inf, data["recurrence"], data["score"]
        )

class Task:

    def __init__(self, name, fatigue, importance, duration, valid_from=None,
                 best_by=None, deadline=None, repeats=0, recurrence="Now and then",
                 created_on=None):
        self.name, self.fatigue, self.importance = name, fatigue, importance
        self.duration, self.valid_from = duration, valid_from
        self.best_by, self.deadline = best_by, deadline
        self.repeats, self.recurrence = repeats, recurrence or timedelta()
        self.created_on = created_on or datetime.now()

    @property
    def score(self) -> int:
        score = Values.importance_scores[self.importance]
        score += (datetime.now() - self.created_on) / timedelta(days=1) * Values.daily_falloff
        return score

    def spawns_when_done(self, date: datetime) -> "Task":
        if self.repeats < 2: return None
        use_valid = self.valid_from and self.valid_from > MIN_DATE and (self.best_by or self.deadline)
        return Task(self.name,
                    self.fatigue,
                    self.importance,
                    self.duration,
                    add_recurrence(self.valid_from if use_valid else date, self.recurrence),
                    add_recurrence(self.best_by, self.recurrence) if self.best_by else None,
                    add_recurrence(self.deadline, self.recurrence) if self.deadline else None,
                    self.repeats-1,
                    self.recurrence, self.created_on)

    def malus_at(self, date: datetime):
        malus, elapsed = 0, date - self.created_on
        if self.deadline:
            avail = (self.deadline - self.created_on)
            if self.recurrence == "Now and then" and 0 < self.repeats < 999:
                avail = avail / self.repeats
            malus += elapsed / avail * Values.deadline_malus
            if date > self.deadline:
                malus *= 2
        if self.best_by:
            malus += elapsed / (self.best_by - self.created_on) * Values.best_by_malus
        return malus

    def save(self):
        return {
            "name": self.name,
            "fatigue": int(self.fatigue),
            "importance": int(self.importance),
            "duration": self.duration.total_seconds(),
            "valid_from": self.valid_from.isoformat() if self.valid_from else None,
            "best_by": self.best_by.isoformat() if self.best_by else None,
            "deadline": self.deadline.isoformat() if self.deadline else None,
            "repeats": self.repeats if self.repeats < inf else 9999,
            "recurrence": self.recurrence,
            "created_on": self.created_on.isoformat()
        }

    @classmethod
    def load(self, data):
        return Task(
            data["name"], data["fatigue"], data["importance"], timedelta(seconds=data["duration"]),
            datetime.fromisoformat(data["valid_from"]) if data["valid_from"] else None,
            datetime.fromisoformat(data["best_by"]) if data["best_by"] else None,
            datetime.fromisoformat(data["deadline"]) if data["deadline"] else None,
            data["repeats"] if data["repeats"] < 9999 else inf, data["recurrence"],
            datetime.fromisoformat(data["created_on"])
        )

class Schedule:

    def __init__(self, tasks, events,
                 past_tasks, past_events,
                 time, name=None, duration=None,
                 fatigue=0, score=0):
        self.tasks, self.events, self.time = tasks, events, time
        self.past_tasks, self.past_events = [], []
        self.name, self.duration = name, duration
        self.fatigue, self.score = fatigue, score

    def add(self, sched):
        hour = timedelta(hours=1)
        self.time += sched.duration
        self.score += sched.score
        self.name, self.duration = sched.name, sched.duration

        decay = exp(-(sched.duration/hour) / 2)
        self.fatigue = sched.fatigue * (1 - decay) + self.fatigue * decay

        if isinstance(sched, Task):
            self.tasks.remove(sched)
            self.past_tasks.append(sched)
            if spawn := sched.spawns_when_done(self.time):
                self.tasks.append(spawn)
        if isinstance(sched, Event):
            self.events.remove(sched)
            self.past_events.append(sched)
            if spawn := sched.spawns_when_done(self.time):
                self.events.append(spawn)

    def generate(self, fatigue_limit=FatigueLevel.HIGH_EFFORT):
        scores = {}
        while len(scores) == 0 or any(len(x) < 20 for x in scores.values()):
            clone = Schedule(self.tasks.copy(),
                                self.events.copy(), [], [],
                                self.time, None, None,
                                self.fatigue,
                                self.score)
            selected, score = clone.simulate(fatigue_limit)
            if not selected in scores:
                scores[selected] = []
            scores[selected].append(score)

        return sorted(scores, key=lambda s: sum(scores[s])/len(scores[s]), reverse=True)

    def next_event(self):
        return min(self.events, key=lambda e: e.start, default=None)

    def simulate(self, fatigue_limit):
        hour, selected, start = timedelta(hours=1), None, self.time

        while self.time < start + timedelta(hours=6):
            limit = fatigue_limit
            if self.events:
                available_time = min(e.start for e in self.events) - self.time
            else:
                available_time = timedelta(hours=23, minutes=59)
            next_event = self.next_event()
            if not (available_time or next_event): break

            available_tasks = [task for task in self.tasks if
                               task.duration < available_time and
                               (not task.valid_from or task.valid_from < self.time) and
                               task.fatigue <= limit]

            while any(available_tasks):
                task = choice(available_tasks)
                if not selected: selected = task
                h, f = self.fatigue, task.fatigue + 3 * bool(task.fatigue)
                p = 1 - (.15/7) * f - (.82/28) * h * f
                if random() < p:
                    self.add(task)
                    break
                self.score = self.score * 0.993
                limit = Values.lower_fatigue[limit]
                available_tasks = [task for task in available_tasks if
                                   task.fatigue <= limit]
            else:
                if available_time:
                    if not selected: selected = Wait(available_time)
                    self.add(Wait(available_time))
                if next_event:
                    if not selected: selected = next_event
                    self.add(next_event)

        if not selected:
            selected = self.next_event()

        for task in self.tasks:
            self.score -= task.malus_at(self.time)
        return selected, self.score

    def save(self):
        return {
            "tasks": [t.save() for t in self.tasks],
            "events": [t.save() for t in self.events],
            "past_tasks": [t.save() for t in self.past_tasks],
            "past_events": [t.save() for t in self.past_events],
            "time": self.time.isoformat(),
            "name": self.name,
            "duration": self.duration.total_seconds() if self.duration else None,
            "fatigue": self.fatigue, "score": self.score
        }

    @classmethod
    def load(self, data):
        return Schedule(
            [Task.load(t) for t in data["tasks"]],
            [Event.load(t) for t in data["events"]],
            [Task.load(t) for t in data["past_tasks"]],
            [Event.load(t) for t in data["past_events"]],
            datetime.fromisoformat(data["time"]),
            data["name"],
            timedelta(seconds=data["duration"]) if data["duration"] else None,
            data["fatigue"], data["score"]
        )

FATIGUE_TO_NAME = {
    FatigueLevel.RELAXING: "Relaxing",
    FatigueLevel.LOW_EFFORT: "Low",
    FatigueLevel.NEUTRAL: "Neutral",
    FatigueLevel.HIGH_EFFORT: "High",
}

FATIGUES = ["Relaxing", "Low", "Neutral", "High"]

NAME_TO_FATIGUE = {b: a for a, b in FATIGUE_TO_NAME.items()}

IMPORTANCE_TO_NAME = {
    ImportanceLevel.RECREATIONAL: "Recreational",
    ImportanceLevel.NICE_TO_HAVE: "Nice to have",
    ImportanceLevel.NORMAL: "Normal",
    ImportanceLevel.IMPORTANT: "Important",
    ImportanceLevel.VITAL: "Vital",
}

IMPORTANCES = ["Recreational", "Nice to have", "Normal", "Important", "Vital"]

NAME_TO_IMPORTANCE = {b: a for a, b in IMPORTANCE_TO_NAME.items()}

"""
# TEST tasks and events:
tasks = {
    Task("Capire perché thelibre.news scarica un file", FatigueLevel.LOW_EFFORT, ImportanceLevel.NICE_TO_HAVE, timedelta(minutes=20)),
    Task("Rispondere a script librenews", FatigueLevel.LOW_EFFORT, ImportanceLevel.NORMAL, timedelta(minutes=5)),
    Task("Pensare racconto per concorso letterario CNGEI", FatigueLevel.NEUTRAL, ImportanceLevel.NICE_TO_HAVE, timedelta(hours=1.5), deadline=datetime(2026, 2, 13, 0, 0, 0)),
    Task("Cambiare lampadine camera e cucina", FatigueLevel.LOW_EFFORT, ImportanceLevel.NICE_TO_HAVE, timedelta(hours=3)),
    Task("Pulire casa", FatigueLevel.NEUTRAL, ImportanceLevel.NORMAL, timedelta(hours=1.5), repeats=inf, recurrence="Week"),
    Task("Leggere capitolo", FatigueLevel.RELAXING, ImportanceLevel.RECREATIONAL, timedelta(minutes=45), repeats=inf),
    Task("Sessione puzzles lichess", FatigueLevel.LOW_EFFORT, ImportanceLevel.NICE_TO_HAVE, timedelta(minutes=30), repeats=inf, recurrence="Few days"),
    Task("Esercizi posizionali scacchi", FatigueLevel.LOW_EFFORT, ImportanceLevel.NICE_TO_HAVE, timedelta(minutes=60), repeats=inf, recurrence="Week"),
    Task("Fare partita blitz + analisi", FatigueLevel.LOW_EFFORT, ImportanceLevel.NICE_TO_HAVE, timedelta(minutes=9), repeats=inf, recurrence="Day"),
    Task("Recuperarsi documentario luca", FatigueLevel.RELAXING, ImportanceLevel.NICE_TO_HAVE, timedelta(hours=2)),
    Task("Fotografare lenti da vendere", FatigueLevel.HIGH_EFFORT, ImportanceLevel.NORMAL, timedelta(hours=1.5)),
    Task("Giocare ai videogiochi", FatigueLevel.RELAXING, ImportanceLevel.RECREATIONAL, timedelta(minutes=45), repeats=inf),
    Task("Guardare film", FatigueLevel.RELAXING, ImportanceLevel.RECREATIONAL, timedelta(hours=2), repeats=inf),
    Task("Cazzeggiare al cellulare", FatigueLevel.RELAXING, ImportanceLevel.RECREATIONAL, timedelta(minutes=10), repeats=inf),
    Task("Passeggiata", FatigueLevel.RELAXING, ImportanceLevel.NICE_TO_HAVE, timedelta(hours=2), repeats=inf, recurrence="Day"),
    Task("Creare domanda su Manifold", FatigueLevel.LOW_EFFORT, ImportanceLevel.NICE_TO_HAVE, timedelta(minutes=15), repeats=inf, recurrence="Week"),
    Task("Investire su Manifold", FatigueLevel.LOW_EFFORT, ImportanceLevel.NICE_TO_HAVE, timedelta(minutes=10), repeats=inf, recurrence="Day"),
    Task("Check per registrazione testata & tirocini UniGe", FatigueLevel.NEUTRAL, ImportanceLevel.NICE_TO_HAVE, timedelta(hours=1)),
    Task("Scrivere recensione StarLite", FatigueLevel.HIGH_EFFORT, ImportanceLevel.IMPORTANT, timedelta(hours=3.5)),
    Task("Scrivere recensione KDE OS", FatigueLevel.HIGH_EFFORT, ImportanceLevel.IMPORTANT, timedelta(hours=3)),
    Task("Scrivere video su UK Age Verification", FatigueLevel.HIGH_EFFORT, ImportanceLevel.IMPORTANT, timedelta(hours=4)),
    Task("Creare nuovo sito portfolio", FatigueLevel.NEUTRAL, ImportanceLevel.NICE_TO_HAVE, timedelta(hours=4)),
    Task("Iscriversi a Polymarket", FatigueLevel.NEUTRAL, ImportanceLevel.NORMAL, timedelta(hours=3)),
    Task("Finire poesia sul tempo", FatigueLevel.NEUTRAL, ImportanceLevel.NORMAL, timedelta(hours=3)),
    Task("Contattare location cortometraggio", FatigueLevel.LOW_EFFORT, ImportanceLevel.IMPORTANT, timedelta(minutes=20), valid_from=datetime(2025, 12, 29, 0, 0, 0)),
    Task("Pensare ad altri posti cortometraggio", FatigueLevel.NEUTRAL, ImportanceLevel.NORMAL, timedelta(hours=1.5)),
    Task("Contattare attrice capobranco", FatigueLevel.LOW_EFFORT, ImportanceLevel.IMPORTANT, timedelta(minutes=5), valid_from=datetime(2025, 12, 29, 0, 0, 0))
}

events = {
    Event("Pranzo", FatigueLevel.RELAXING, datetime.now().replace(hour=14, minute=0), timedelta(hours=1, minutes=30), repeats=inf, recurrence="Day"),
    Event("Cena", FatigueLevel.RELAXING, datetime.now().replace(hour=21, minute=0), timedelta(hours=1, minutes=30), repeats=inf, recurrence="Day"),
    Event("Dormire", FatigueLevel.RELAXING, datetime.now().replace(hour=23, minute=30), timedelta(hours=8, minutes=45), repeats=inf, recurrence="Day")
}
"""
"""
import json
now = datetime.now()
with open("logs.json", 'r') as f:
    s = Schedule.load(json.load(f))

for i in range(40):
    t, *_ = s.generate()
    s.add(t)
    print(t.name, s.fatigue)
"""

