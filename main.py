from datetime import datetime, date, time, timedelta
import json, M5, math, gc
from time import sleep

from tasks import *
from graphics import *
from budget import *

class Mirtillo(App):

    FILE = '/flash/logs.json'
    B_FILE = '/flash/temp.json'
    TRACK_FILE = '/flash/track.json'

    def __init__(self):
        super().__init__()
        self.load()
        self.pagedview = PagedView({
                "Tasks": self.tasks_page(),
                "Events": self.events_page(),
                "Clock": self.clock_page(),
                "Budget": self.track_page()
            }, ["Tasks", "Clock", "Budget", "Events"], "Clock",
            x=self.x, y=self.y,
            width=self.width, height=self.height)
        self.stack.append(self.pagedview)
        self.open_screensaver()

    def save(self):
        with open(self.FILE, 'w') as file:
            json.dump(self.schedule.save(), file)
            file.flush()
        with open(self.B_FILE, 'w') as file:
            json.dump(self.schedule.save(), file)
            file.flush()
        with open(self.TRACK_FILE, 'w') as file:
            json.dump([t.save() for t in self.tracked], file)
            file.flush()

    def load(self):
        try:
            with open(self.FILE, 'r') as f:
                self.schedule = Schedule.load(json.load(f))
        except OSError:
            print("File not found or invalid. Returning empty schedule.")
            self.schedule = Schedule([], [], [], [], datetime.now() + timedelta(hours=1), "Set up schedule", timedelta(hours=1))
        try:
            with open(self.TRACK_FILE, 'r') as f:
                self.tracked = [TrackedValue.load(d) for d in json.load(f)]
        except:
            print("File not found or invalid. Returning empty schedule.")
            self.tracked = [
                TrackedValue(0, 1300, "kcal"), TrackedValue(0, 20, "eur")
            ]

    def tick(self):
        now = datetime.now()

        if now > self.schedule.time and len(self.stack) == 1:
            self.schedule.events = [ev for ev in self.schedule.events if ev.start + ev.duration > now]
            next_event = self.schedule.next_event()
            if next_event and now > next_event.start:
                self.start(next_event)
                return

            M5.Speaker.tone(4000, 100)
            self.push(Dialog(ColumnLayout(
                Button("Time's up!", pressed=True, active=False),
                MultiPicker(self, ["5 minutes", "15 minutes", "30 minutes", "1 hour",
                                   "2 hours", "6 hours", "12 hours", "1 day", "7 days"], "Extend current item", self.extend_time),
                Button("Generate new item to do", on_up=self.mood_track),
                TextPicker(self, "Set new item to do", lambda t: (self.pop() or self.add_event(t)), reset=True),
                Button("Start next event early", on_up=self.start_event_early),
                width=int(M5.Lcd.width()*0.8),
                height=int(M5.Lcd.height()*0.8)
            )))

        super().tick()

    def start_event_early(self):
        self.pop()
        next_event = self.schedule.next_event()
        if next_event:
            self.start(next_event)
        return

    def shutdown(self):
        if len(self.stack) == 1:
            self.open_screensaver()
            CANVAS.commit()
        sleep(0.1)
        if datetime.now() > self.schedule.time + timedelta(minutes=30):
            M5.Power.powerOff()
        if datetime.now() > self.schedule.time:
            sortOfLightSleep(10 * 60)
            self.pop()
            self.open_screensaver()
            return
        diff = self.schedule.time - datetime.now()
        wakeup = min(diff, max(timedelta(minutes=6), diff / 5), timedelta(seconds=15300))
        seconds = int(wakeup.total_seconds())
        if seconds > 30 * 60:
            M5.Power.timerSleep(seconds)
        else:
            sortOfLightSleep(seconds)
            self.pop()
            self.open_screensaver()

    def extend_time(self, element):
        self.pop()
        deltas = {
            "5 minutes": timedelta(minutes=5),
            "15 minutes": timedelta(minutes=15),
            "30 minutes": timedelta(minutes=30),
            "1 hour": timedelta(minutes=60),
            "2 hours": timedelta(minutes=120),
            "6 hours": timedelta(minutes=360),
            "12 hours": timedelta(minutes=720),
            "1 day": timedelta(minutes=1440),
            "7 days": timedelta(minutes=10080),
        }
        self.schedule.time += deltas[element]
        self.schedule.duration += deltas[element]
        self.refresh()

    def mood_track(self):
        self.pop()
        self.push(Dialog(ColumnLayout(
            Button("Energy tracking:", pressed=True, active=False),
            Button("Sick", on_up=lambda: self.generate(FatigueLevel.RELAXING)),
            Button("Get by", on_up=lambda: self.generate(FatigueLevel.LOW_EFFORT)),
            Button("Okay", on_up=lambda: self.generate(FatigueLevel.NEUTRAL)),
            Button("Full energy", on_up=lambda: self.generate(FatigueLevel.HIGH_EFFORT)),
            width=int(M5.Lcd.width()*0.8),
            height=int(M5.Lcd.height()*0.66)
        )))

    def generate(self, fatigue):
        self.pop()
        self.push(Button("Please wait...", active=False))
        CANVAS.request_mode(M5.Lcd.EPDMode.EPD_QUALITY)
        CANVAS.commit()
        self.schedule.add(Wait(datetime.now() - self.schedule.time))
        options = list(reversed(self.schedule.generate(fatigue)))
        self.propose_task(fatigue, options)

    def start(self, item):
        self.schedule.add(Wait(datetime.now() - self.schedule.time))
        self.schedule.add(item)
        if isinstance(item, Event):
            item.duration = item.start + item.duration - datetime.now()
            item.start = datetime.now()
        self.refresh()

    def propose_task(self, fatigue, options):
        self.pop()
        if not options:
            self.start(Wait(timedelta(hours=1)))
            return
        top = options.pop()
        if isinstance(top, Task):
            self.push(Dialog(ColumnLayout(
                Button(top.name, pressed=True, active=False),
                Button("Accept item", on_up=lambda: (self.pop() or self.start(top))),
                Button("Unable to do item", on_up=lambda: self.propose_task(fatigue, options)),
                Button("Generate easier item", on_up=lambda: self.generate(Values.lower_fatigue[fatigue])),
                Button("Generate relaxing item", on_up=lambda: self.generate(FatigueLevel.RELAXING)),
                width=int(M5.Lcd.width()*0.8),
                height=int(M5.Lcd.height()*0.66)
            )))
        else:
            self.start(top)

    def refresh(self):
        self.save()
        self.pagedview.pages = {
            "Tasks": self.tasks_page(),
            "Events": self.events_page(),
            "Clock": self.clock_page(),
            "Budget": self.track_page()
        }
        self.pagedview.full_relayout()
        if self.children == [self.pagedview]: self.draw()

    def tasks_page(self):

        def sort_score(task):
            if task.valid_from and datetime.now() > task.valid_from:
                return 0
            return task.score + task.malus_at(datetime.now())

        return ColumnLayout(ScrollableList(
                RowLayout(
                    Spacer(width=1),
                    Button("Name", width=11.5, active=False, left_align=True),
                    Spacer(width=1),
                    Button("Imp", width=2, active=False),
                    Button("Fat", width=2, active=False),
                    Spacer(width=0.5),
                    height=40
                ),
                *[RowLayout(
                    Spacer(width=1),
                    Button(task.name, width=12, left_align=True,
                        on_up=lambda t=task: self.push(self.task_dialog(t)) ),
                    Spacer(width=1),
                    Indicator(task.importance / 5, width=1),
                    Spacer(width=1),
                    Indicator(task.fatigue / 4, width=1),
                    Spacer(width=1),
                    height=40
                )
                for task in sorted(self.schedule.tasks, reverse=True, key=sort_score)
            ]),
            TextPicker(self, "Add task...", self.add_task, height=0.05, roundness=0, reset=True, pressed=True)
        )

    def add_task(self, name):
        if not name: return
        new_task = Task(name, FatigueLevel.NEUTRAL, ImportanceLevel.NORMAL, timedelta(minutes=5))
        self.schedule.tasks.append(new_task)
        self.push(self.task_dialog(new_task))
        self.refresh()

    def open_screensaver(self):
        self.push(ScreenSaver(self, Clock(
            self.schedule.name,
            self.schedule.time - self.schedule.duration,
            self.schedule.time,
        )))

    def toggle_volume(self):
        if M5.Speaker.getVolumePercentage() > 0.5:
            M5.Speaker.setVolumePercentage(0)
        else:
            M5.Speaker.setVolumePercentage(1)
        M5.Speaker.tone(4000, 100)

    def clock_page(self):
        next_event = self.schedule.next_event()
        return ColumnLayout(
            RowLayout(
                LiveButton(lambda: "Audio: " + ("on" if M5.Speaker.getVolumePercentage() > 0.5 else "off"),
                            on_up=self.toggle_volume),
                LiveButton(lambda: f"Battery: {M5.Power.getBatteryLevel()}%", active=False),
                Frame(Button("Exit", on_up=self.shutdown), width=0.5),
                height=0.1
            ),
            Clock(
                self.schedule.name,
                self.schedule.time - self.schedule.duration,
                self.schedule.time,
            ),
            Button(f"Next event, at {next_event.start.hour:02}:{next_event.start.minute:02}:" if next_event else "No event upcoming.",
                   active=False, height=0.05),
            Button(next_event.name if next_event else "",
                   active=False, height=0.05),
            Spacer(height=0.02),
            RowLayout(
                Spacer(),
                Frame(Button("Item done!", on_up=self.early_done)),
                Spacer(),
                height=0.1
            ),
            Spacer(height=0.02),
            width = self.width, height = self.height
        )

    def early_done(self):
        self.schedule.time = datetime.now()

    def task_dialog(self, task):
        return Dialog(ColumnLayout(
            TextPicker(self, task.name, lambda x: (setattr(task, "name", x) or self.refresh()), pressed=True),
            RowLayout(
                Button("Effort", active=False),
                MultiPicker(self, FATIGUES,
                            FATIGUE_TO_NAME[task.fatigue],
                            lambda x: (setattr(task, "fatigue", NAME_TO_FATIGUE[x]) or self.refresh()))
            ),
            RowLayout(
                Button("Importance", active=False),
                MultiPicker(self, IMPORTANCES,
                            IMPORTANCE_TO_NAME[task.importance],
                            lambda x: (setattr(task, "importance", NAME_TO_IMPORTANCE[x]) or self.refresh()))
            ),
            RowLayout(
                Button("Duration", active=False),
                TimePicker(self, task.duration, lambda x: (setattr(task, "duration", x) or self.save()))
            ),
            RowLayout(
                Button("Valid from", active=False),
                DatePicker(self, task.valid_from, lambda x: (setattr(task, "valid_from", x) or self.save()))
            ),
            RowLayout(
                Button("Best by", active=False),
                DatePicker(self, task.best_by, lambda x: (setattr(task, "best_by", x) or self.save()))
            ),
            RowLayout(
                Button("Deadline", active=False),
                DatePicker(self, task.deadline, lambda x: (setattr(task, "deadline", x) or self.save()))
            ),
            RowLayout(
                Button("Repeats", active=False),
                TimesPicker(self, task.repeats, lambda x: (setattr(task, "repeats", x) or self.save()))
            ),
            RowLayout(
                Button("Repeats every", active=False),
                MultiPicker(self, ["Now and then","Day", "Few days", "Week", "Month", "Year"], task.recurrence,
                            lambda x: (setattr(task, "recurrence", x) or self.save()))
            ),
            Frame(RowLayout(
                Button("Delete", on_up=lambda t=task: (self.delete_task(t) or self.pop())),
                Button("Close", on_up=self.pop),
            )),
            width=int(M5.Lcd.width()*0.8),
            height=int(M5.Lcd.height()*0.9)
        ))

    def delete_task(self, task):
        self.schedule.tasks.remove(task)
        self.schedule.past_tasks.append(task)
        self.refresh()

    def events_page(self):
        return ColumnLayout(ScrollableList(
                RowLayout(
                    Spacer(width=1),
                    Button("Name", width=9, active=False, left_align=True),
                    Button("Start", width=7, active=False),
                    Button("Dur", width=3, active=False),
                    Spacer(width=1),
                    height=40
                ),
                *[RowLayout(
                    Spacer(width=1),
                    Button(ev.name, width=9, left_align=True,
                        on_up=lambda e=ev: self.push(self.event_dialog(e)) ),
                    Button(f"{ev.start.day:02}/{ev.start.month:02} {ev.start.hour:02}:{ev.start.minute:02}", width=7, active=False),
                    Button(f"{ev.duration.seconds//3600}:{(ev.duration.seconds//60)%60:02}", width=3, active=False),
                    Spacer(width=1),
                    height=40
                )
                for ev in sorted(self.schedule.events, key=lambda e: e.start)]
            ),
            TextPicker(self, "Add event...", self.add_event, height=0.05, roundness=0, reset=True, pressed=True)
        )

    def track_page(self):
        return ColumnLayout(ScrollableList(
                *[ColumnLayout(
                    Frame(
                        ColumnLayout(
                            TextPicker(self, str(t), lambda x, t=t: (setattr(t, "suffix", x) or self.refresh()), pressed=True, reset=True, height=2),
                            RowLayout(
                                Button("Add", on_up=NumberPicker(self, 0, lambda x, t=t: t.change(x) or self.refresh()).open_dialog),
                                Button("Subtract", on_up=NumberPicker(self, 0, lambda x, t=t: t.change(-x) or self.refresh()).open_dialog),
                                Button("Set rate", on_up=NumberPicker(self, t.rate, lambda x, t=t: setattr(t, "rate", x) or self.save()).open_dialog),
                                Button("Delete", on_up=(lambda t=t: self.tracked.remove(t) or self.refresh()))
                            )
                        ),
                        height=1
                    ),
                    Spacer(height=0.1),
                    height=250
                ) for t in sorted(self.tracked, key=lambda t: t.edit, reverse=True)]
            ),
            TextPicker(self, "Add tracked value...", self.add_tracked_value, height=0.05, roundness=0, reset=True, pressed=True)
        )

    def add_tracked_value(self, name):
        if not name: return
        self.tracked.append(TrackedValue(0, 0, name))
        self.refresh()

    def add_event(self, name):
        if not name: return
        new_event = Event(name, FatigueLevel.NEUTRAL, datetime.now(), timedelta(hours=1))
        self.schedule.events.append(new_event)
        self.push(self.event_dialog(new_event))
        self.refresh()

    def event_dialog(self, event):
        zero = datetime.now().replace(hour=0, minute=0)
        set_date = lambda d: setattr(event, "start", datetime.combine(d.date(), event.start.time()))
        set_time = lambda t: setattr(event, "start", datetime.combine(event.start.date(), (zero + t).time()))

        return Dialog(ColumnLayout(
            TextPicker(self, event.name, lambda x: (setattr(event, "name", x) or self.refresh()), pressed=True),
            RowLayout(
                Button("Effort", active=False),
                MultiPicker(self, FATIGUES,
                            FATIGUE_TO_NAME[event.fatigue],
                            lambda x: (setattr(event, "fatigue", NAME_TO_FATIGUE[x]) or self.save()))
            ),
            RowLayout(
                Button("Start Date", active=False),
                DatePicker(self, event.start, lambda x: (set_date(x) or self.refresh()), unselectable=False)
            ),
            RowLayout(
                Button("Start Time", active=False),
                TimePicker(self, timedelta(hours=event.start.hour, minutes=event.start.minute),
                           lambda x: (set_time(x) or self.refresh()))
            ),
            RowLayout(
                Button("Duration", active=False),
                TimePicker(self, event.duration, lambda x: (setattr(event, "duration", x) or self.refresh()))
            ),
            RowLayout(
                Button("Repeats", active=False),
                TimesPicker(self, event.repeats, lambda x: (setattr(event, "repeats", x) or self.save()))
            ),
            RowLayout(
                Button("Repeats every", active=False),
                MultiPicker(self, ["Day", "Few days", "Week", "Month", "Year"], event.recurrence,
                            lambda x: (setattr(event, "recurrence", x) or self.save()))
            ),
            Frame(RowLayout(
                Button("Delete", on_up=lambda e=event: (self.delete_event(e) or self.pop())),
                Button("Close", on_up=self.pop),
            )),
            width=int(M5.Lcd.width()*0.8),
            height=int(M5.Lcd.height()*0.9)
        ))

    def delete_event(self, event):
        self.schedule.events.remove(event)
        self.schedule.past_events.append(event)
        self.refresh()

M5.begin()
m = Mirtillo()

while True:
    try:
        M5.update()
        m.update()
        sleep(0.02)
    except KeyboardInterrupt:
        M5.Lcd.endWrite()
        break
