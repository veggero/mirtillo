from datetime import datetime, date, time, timedelta
from time import sleep
import random
import math
import M5

# In case it was stuck from a previous state
M5.Lcd.endWrite()
M5.update()

WHITE = 0xffffff
BLACK = 0x000000

def sortOfLightSleep(seconds, nap_duration_ms=800):

    M5.update()
    while M5.Touch.getCount() > 0:
        M5.update()
        sleep(0.05)

    end_time = datetime.now() + timedelta(seconds=seconds)

    while datetime.now() < end_time:
        M5.Power.lightSleep(nap_duration_ms * 1000, False)

        M5.update()
        if M5.Touch.getCount() > 0:
            print("Touch detected! Waking up.")
            break

class CanvasManager:

    PRIORITIES = {
        M5.Lcd.EPDMode.EPD_QUALITY: 4,
        M5.Lcd.EPDMode.EPD_TEXT: 3,
        M5.Lcd.EPDMode.EPD_FAST: 2,
        M5.Lcd.EPDMode.EPD_FASTEST: 1,
        None: 0
    }

    def __init__(self):
        self.canvas = M5.Lcd
        M5.Lcd.startWrite()
        self.mode = None

    def request_mode(self, mode):
        if self.PRIORITIES[mode] > self.PRIORITIES[self.mode]:
            self.mode = mode

    def commit(self):
        if self.mode:
            M5.Lcd.setEpdMode(self.mode)
            M5.Lcd.endWrite()
            M5.update()
            M5.Lcd.startWrite()
            self.mode = None

CANVAS = CanvasManager()

class Widget:

    drawEpdMode = M5.Lcd.EPDMode.EPD_FASTEST

    def __init__(self, *children, x=None, y=None, width=None, height=None, pressed=False):
        self.x, self.y, self.width, self.height = x, y, width, height
        self.pressed, self.children = pressed, children

    def draw(self):
        self.paint(CANVAS.canvas)
        CANVAS.request_mode(self.drawEpdMode)
        for child in self.children:
            child.draw()

    def paint(self, canvas): NotImplemented

    def tick(self):
        for child in self.children:
            child.tick()

    def children_at(self, x, y):
        for widget in reversed(self.children):
            if widget.x <= x <= widget.x + widget.width and \
                widget.y <= y <= widget.y + widget.height:
                return widget

    def on_pressed(self, x, y):
        self.pressed = self.children_at(x, y)
        if self.pressed:
            return self.pressed.on_pressed(x, y)

    def on_release(self):
        if self.pressed:
            self.pressed, el = None, self.pressed.on_release()
            return el

class Spacer(Widget):

    def paint(self, canvas):
        canvas.fillRect(self.x, self.y, self.width, self.height, WHITE)

class Layout(Widget):

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not None in (self.x, self.y, self.width, self.height):
            self.full_relayout()

    # TODO merge this with Widget.draw, computing
    # layouts at drawing time
    def full_relayout(self):
        self.relayout()
        for child in self.children:
            if isinstance(child, Layout):
                child.full_relayout()

    def relayout(self): NotImplemented

class RowLayout(Layout):

    def relayout(self):
        total, at = sum(c.width or 1 for c in self.children), 0
        for child in self.children:
            child.x = round(self.width / total * at + self.x)
            at += (child.width or 1)
            child.width = round(self.width / total * (child.width or 1))
            child.y, child.height = self.y, self.height

class ColumnLayout(Layout):

    def relayout(self):
        total, at = sum(c.height or 1 for c in self.children), 0
        for child in self.children:
            child.y = round(self.height / total * at + self.y)
            at += (child.height or 1)
            child.height = round(self.height / total * (child.height or 1))
            child.x, child.width = self.x, self.width

class Calendar(Layout):

    drawEpdMode = M5.Lcd.EPDMode.EPD_QUALITY

    def __init__(self, selected=None, on_selected=(lambda: None), **kwargs):
        self.date, self.on_selected = selected, on_selected
        date = self.date or datetime.now()
        self.year, self.month = date.year, date.month
        super().__init__(**kwargs)

    def relayout(self):
        month_days = (date(self.year + bool(self.month == 12), self.month % 12 + 1, 1) - date(self.year, self.month, 1)).days
        months = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
                  "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        header = RowLayout(Button("<<"), Button("<"),
                           Button(f"{months[self.month]} {self.year}", active=False, width=2),
                           Button(">"), Button(">>"))
        weeks = RowLayout(*[Button(d, active=False) for d in "Mo Tu We Th Fr Sa Su".split()])
        first = date(self.year, self.month, 1)
        days = [Spacer() for i in range(first.weekday())]
        dates = [datetime(self.year, self.month, i+1) for i in range(month_days)]
        days += [Button(str(d.day), pressed=((d == self.date) if self.date else False), on_up=lambda d=d: self.on_selected(d))
                 for d in dates]
        if len(days) % 7:
            days += [Spacer() for i in range(7 - len(days) % 7)]
        rows = [RowLayout(*days[i:i+7]) for i in range(0, len(days), 7)]
        self.children = [ColumnLayout(
            header, weeks, *rows,
            x=self.x, y=self.y, width=self.width, height=self.height
        )]

    def on_pressed(self, x, y):
        child = super().on_pressed(x, y)
        if not child or not isinstance(child, Button): return
        if child.text == "<<": self.year -= 1
        elif child.text == ">>": self.year += 1
        elif child.text == "<": self.month -= 1
        elif child.text == ">": self.month += 1
        else: return
        if self.month == 0:
            self.year -= 1
            self.month = 12
        if self.month == 13:
            self.year += 1
            self.month = 1
        self.full_relayout()
        self.draw()

class Keyboard(Layout):

    drawEpdMode = M5.Lcd.EPDMode.EPD_QUALITY

    def __init__(self, keyboard, on_selected=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.on_selected = on_selected

        QWERTY = False
        if QWERTY:
            self.lower = ColumnLayout(
                RowLayout(*[Button(el) for el in "qwertyuiop"]),
                RowLayout(Spacer(width=0.5), *[Button(el) for el in "asdfghjkl"], Spacer(width=0.5)),
                RowLayout(Button("up", width=1.5, on_up=lambda: self.set_keyboard(self.upper)),
                        *[Button(el) for el in "zxcvbnm"],
                        Button("del", width=1.5)),
                RowLayout(Button("123", width=1.5, on_up=lambda: self.set_keyboard(self.num)),
                        Button("'"),
                        Button(" ", width=5), Button("."),
                        Button("ok", width=1.5)),
                x=self.x, y=self.y, width=self.width, height=self.height
            )
            self.upper = ColumnLayout(
                RowLayout(*[Button(el) for el in "qwertyuiop".upper()]),
                RowLayout(Spacer(width=0.5), *[Button(el) for el in "asdfghjkl".upper()], Spacer(width=0.5)),
                RowLayout(Button("dn", width=1.5, on_up=lambda: self.set_keyboard(self.lower)),
                        *[Button(el) for el in "zxcvbnm".upper()],
                        Button("del", width=1.5)),
                RowLayout(Button("123", width=1.5, on_up=lambda: self.set_keyboard(self.num)),
                        Button("'"),
                        Button(" ", width=5), Button("."),
                        Button("ok", width=1.5)),
                x=self.x, y=self.y, width=self.width, height=self.height
            )
        else:
            self.lower = ColumnLayout(
                RowLayout(*[Button(el) for el in "',.pyfgcrl"]),
                RowLayout(*[Button(el) for el in "aoeuidhtns"]),
                RowLayout(Button("up", width=1.5, on_up=lambda: self.set_keyboard(self.upper)),
                        *[Button(el) for el in "jkxbmwv"],
                        Button("del", width=1.5)),
                RowLayout(Button("123", width=1.5, on_up=lambda: self.set_keyboard(self.num)),
                        Button("q"),
                        Button(" ", width=5), Button("z"),
                        Button("ok", width=1.5)),
                x=self.x, y=self.y, width=self.width, height=self.height
            )
            self.upper = ColumnLayout(
                RowLayout(*[Button(el) for el in "',.pyfgcrl".upper()]),
                RowLayout(*[Button(el) for el in "aoeuidhtns".upper()]),
                RowLayout(Button("dn", width=1.5, on_up=lambda: self.set_keyboard(self.lower)),
                        *[Button(el) for el in "jkxbmwv".upper()],
                        Button("del", width=1.5)),
                RowLayout(Button("123", width=1.5, on_up=lambda: self.set_keyboard(self.num)),
                        Button("Q"),
                        Button(" ", width=5), Button("Z"),
                        Button("ok", width=1.5)),
                x=self.x, y=self.y, width=self.width, height=self.height
            )

        self.num = ColumnLayout(
            RowLayout(Button("1"), Button("2"), Button("3"),
                      Button("abc", on_up=lambda: self.set_keyboard(self.lower))),
            RowLayout(Button("4"), Button("5"), Button("6"), Button(":")),
            RowLayout(Button("7"), Button("8"), Button("9"), Button("del")),
            RowLayout(Spacer(), Button("0"), Spacer(), Button("ok")),
            x=self.x, y=self.y, width=self.width, height=self.height
        )
        self.times = ColumnLayout(
            RowLayout(Button("1"), Button("2"), Button("3"), Button("")),
            RowLayout(Button("4"), Button("5"), Button("6"), Button("inf")),
            RowLayout(Button("7"), Button("8"), Button("9"), Button("del")),
            RowLayout(Spacer(), Button("0"), Spacer(), Button("ok")),
            x=self.x, y=self.y, width=self.width, height=self.height
        )
        if keyboard == "lower":
            self.children = [self.lower]
        if keyboard == "upper":
            self.children = [self.upper]
        if keyboard == "num":
            self.children = [self.num]
        if keyboard == "times":
            self.children = [self.times]

    def on_release(self):
        child = super().on_release()
        if child and self.on_selected:
            self.on_selected(child.text)

    def relayout(self):
        child = self.children[0]
        child.x, child.y = self.x, self.y
        child.width, child.height = self.width, self.height

    def set_keyboard(self, keyboard):
        self.children = [keyboard]
        self.full_relayout()
        self.draw()

def wrap(canvas, text, at, font):
    while canvas.textWidth(text, font) > at:
        text = text[:-4] + '...'
    return text

def drawCenteredText(canvas, x, y, width, text, font, left_align=False):
    canvas.setFont(font)
    text = wrap(canvas, text, width, font)
    tw = canvas.textWidth(text, font)
    th = canvas.fontHeight(font)
    canvas.setCursor(x - (0 if left_align else tw // 2), y - th // 2)
    canvas.printf(text)

class Button(Widget):

    def __init__(self, text='', roundness=10, font=M5.Widgets.FONTS.DejaVu24, active=True,
                 left_align=False, on_up=None, on_down=None, **kwargs):
        super().__init__(**kwargs)
        self.left_align, self.on_up, self.on_down = left_align, on_up, on_down
        self.text, self.roundness, self.font, self.active = text, roundness, font, active

    def paint(self, canvas):
        fore, back = (WHITE, BLACK) if self.pressed else (BLACK, WHITE)
        canvas.fillRoundRect(self.x, self.y, self.width, self.height, self.roundness, back)
        canvas.setTextColor(fore, back)
        drawCenteredText(canvas, self.x + (self.roundness if self.left_align else self.width // 2),
                         self.y + self.height // 2, self.width,
                         self.text, self.font, self.left_align)

    def on_pressed(self, x, y):
        if self.active:
            self.pressed = True
            self.draw()
            if self.on_down:
                self.on_down()
        return self

    def on_release(self):
        if self.active:
            self.pressed = False
            self.draw()
            if self.on_up:
                self.on_up()
        return self

class Indicator(Widget):

    def __init__(self, value, roundness=10, **kwargs):
        super().__init__(**kwargs)
        self.value, self.roundness = value, roundness

    def paint(self, canvas):
        cx, cy = self.x + self.width // 2, self.y + self.height // 2
        r = min(self.width, self.height) // 2 * 0.9
        canvas.fillCircle(cx, cy, int(r * (self.value ** 0.5)), BLACK)

class Frame(Layout):

    def __init__(self, *args, margin=5, padding=5, roundness=10, border=BLACK, **kwargs):
        self.margin, self.padding, self.roundness, self.border = margin, padding, roundness, border
        super().__init__(*args, **kwargs)

    def relayout(self):
        assert len(self.children) == 1, "Frames should only have one child"
        child, tot = self.children[0], self.margin + self.padding
        child.x, child.y = self.x + tot, self.y + tot
        child.width, child.height = self.width - 2 * tot, self.height -  2 * tot

    def paint(self, canvas):
        canvas.drawRoundRect(self.x + self.padding, self.y + self.padding,
                             self.width - 2 * self.padding, self.height - 2 * self.padding,
                             self.roundness, self.border)

class TabSwitch(RowLayout):

    drawEpdMode = M5.Lcd.EPDMode.EPD_QUALITY

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        assert all(isinstance(el, Button) for el in self.children)
        self.pressed = next((b for b in self.children if b.pressed), self.children[0])

    def on_release(self): pass

    def on_pressed(self, x, y):
        child = self.children_at(x, y)
        if child and not child is self.pressed:
            child.on_pressed(x, y)
            self.pressed.on_release()
            self.pressed = child
        return self

class Dialog(Layout):

    drawEpdMode = M5.Lcd.EPDMode.EPD_QUALITY

    def __init__(self, child, *args, **kwargs):
        super().__init__(child, x=0, y=0, width=M5.Lcd.width(), height=M5.Lcd.height())

    def relayout(self):
        assert len(self.children) == 1, "Dialogs should only have one child"
        child = self.children[0]
        child.x, child.y = (self.width - child.width) // 2, (self.height - child.height) // 2

    def paint(self, canvas):
        canvas.fillScreen(BLACK)
        padding, child = 20, self.children[0]
        canvas.fillRoundRect(child.x - padding, child.y - padding,
                             child.width + padding * 2,
                             child.height + padding * 2,
                             padding, WHITE)

class Clock(Layout):

    drawEpdMode = M5.Lcd.EPDMode.EPD_TEXT

    def __init__(self, text, start, end, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.text, self.start, self.end = text, start, end
        self.ticks, self.display = 0, None

    def relayout(self):
        self.rad = min(self.width, self.height) // 2 - 30

    def coord(self, i):
        alfa = (i / 60) * 2 * math.pi
        rad = self.rad if i % 2 else self.rad - 20
        cx, cy = self.x + self.width // 2, self.y + self.height // 2
        return int(math.sin(alfa) * rad + cx), int(-math.cos(alfa) * rad + cy)

    def draw_ticks(self, canvas, until):
        for i in range(self.ticks, until):
            CANVAS.request_mode(M5.Lcd.EPDMode.EPD_FASTEST)
            canvas.fillCircle(*self.coord(i), 8, BLACK)
            self.ticks = i + 1

    def ticks_at(self, time):
        tot = (self.end - self.start).seconds
        at = (time - self.start).seconds
        self.on_release()
        return max(min(round(60 * (at / tot)), 60), 0)

    def set_text(self, canvas, text):
        if text != self.display:
            CANVAS.request_mode(M5.Lcd.EPDMode.EPD_TEXT)
            self.draw_ticks(canvas, self.ticks_at(datetime.now()))
            canvas.setTextColor(BLACK, WHITE)
            drawCenteredText(canvas, self.x + self.width // 2, self.y + self.height // 2,
                            self.width, text, M5.Widgets.FONTS.DejaVu72)
            self.display = text

    def tick(self):
        now = datetime.now()
        self.draw_ticks(CANVAS.canvas, self.ticks_at(now))
        self.set_text(CANVAS.canvas, self.text_at(now))

    def text_at(self, time):
        if self.end < time: return " Done! "
        at = (self.end - time).seconds
        hours, minutes, seconds = at // 3600, max(at // 60 % 60, 1), at % 60
        return f" {hours:02d}:{minutes:02d} "

    def paint(self, canvas):
        now = datetime.now()
        self.ticks, self.display = 0, None
        for i in range(0, 60):
            canvas.drawCircle(*self.coord(i), 8, BLACK)
        self.draw_ticks(canvas, self.ticks_at(now))
        self.set_text(canvas, self.text_at(now))
        canvas.setTextColor(BLACK, WHITE)
        drawCenteredText(canvas, self.x + self.width // 2, self.y + self.height // 2 - 55,
                         self.width, self.text, M5.Widgets.FONTS.DejaVu12)

class PageTurner(Widget):

    def __init__(self, direction, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.direction = direction

    def paint(self, canvas):
        canvas.fillRect(self.x, self.y, self.width, self.height, BLACK)
        x, y, width, height = self.x + 4, self.y, self.width - 8, self.height
        if self.direction:
            canvas.fillTriangle(x, y + height // 2,
                                x + width, y + height // 2 + width,
                                x + width, y + height // 2 - width, WHITE)
        else:
            canvas.fillTriangle(x + width, y + height // 2,
                                x, y + height // 2 + width,
                                x, y + height // 2 - width, WHITE)

    def on_pressed(self, x, y): return self

class ScrollableList(Layout):

    drawEpdMode = M5.Lcd.EPDMode.EPD_QUALITY

    def __init__(self, *items, **kwargs):
        self.items = items
        self.margin = 20
        self.page = 0
        super().__init__(**kwargs)

    def relayout(self):
        self.left = PageTurner(True, x=self.x, y=self.y,
                               width=self.margin, height=self.height)
        self.right = PageTurner(False, x=self.width + self.x - self.margin,
                                y=self.y, width=self.margin, height=self.height)
        self.pages, height = [[]], 0
        for item in self.items:
            item.x, item.width = self.x + self.margin, self.width - self.margin * 2
            if height + item.height > self.height:
                self.pages.append([])
                height = 0
            item.y = height
            height += item.height
            self.pages[-1].append(item)
        self.page = self.page % len(self.pages)
        self.children = self.pages[self.page] + [self.left, self.right]

    def on_pressed(self, x, y):
        el = super().on_pressed(x, y)
        if el is self.left:
            self.page = (self.page - 1) % len(self.pages)
        elif el is self.right:
            self.page = (self.page + 1) % len(self.pages)
        else: return el
        self.children = self.pages[self.page] + [self.left, self.right]
        self.full_relayout()
        self.draw()

    def paint(self, canvas):
        canvas.fillRect(self.x, self.y, self.width, self.height, WHITE)

class PagedView(Layout):

    drawEpdMode = M5.Lcd.EPDMode.EPD_QUALITY

    def __init__(self, pages, order, page, *args, **kwargs):
        self.pages, self.order, self.page = pages, order, page
        self.tab_height = 75
        super().__init__(*args, **kwargs)

    def relayout(self):
        self.switch = Frame(TabSwitch(
            *[Button(name, pressed=(name==self.page),
                     on_down=lambda n=name: self.set_page(n)) for name in self.order]
        ), x=self.x, y=self.height-self.tab_height,
            width=self.width, height=self.tab_height)
        child = self.pages[self.page]
        self.children = [self.switch, child]
        child.x, child.y = self.x, self.y
        child.height, child.width = self.height - self.tab_height, self.width

    def paint(self, canvas):
        canvas.fillRect(self.x, self.y, self.width, self.height - self.tab_height)

    def set_page(self, page):
        if page == self.page: return
        self.page = page
        self.full_relayout()
        self.draw()

class Centered(Layout):

    def relayout(self):
        assert len(self.children) == 1, "Centered should only have one child"
        el = self.children[0]
        el.x = self.x + (self.width - el.width) // 2
        el.y = self.y + (self.height - el.height) // 2

class Stack(Layout):

    def __init__(self, **kwargs):
        self.children, self.stack = [], []
        super().__init__(**kwargs)

    def relayout(self):
        if not self.children: return
        child = self.children[0]
        child.x, child.y = self.x, self.y
        child.width, child.height = self.width, self.height

    def push(self, element):
        self.stack.append(element)
        self.children = [element]
        self.full_relayout()
        self.draw()

    def pop(self):
        self.stack.pop()
        if self.stack: self.children = [self.stack[-1]]
        else: self.children = []
        self.full_relayout()
        self.draw()

class TimesPicker(Button):

    drawEpdMode = M5.Lcd.EPDMode.EPD_QUALITY

    def __init__(self, stack, num, on_selected=None, **kwargs):
        self.num, self.on_selected, self.stack = num, on_selected, stack
        super().__init__(self.numstring(), **kwargs, on_up=self.open_dialog)

    def numstring(self):
        return f"{self.num} times" if self.num != float("inf") else "Forever"

    def open_dialog(self):
        self.display = Button(self.numstring(), active=False, pressed=True,
                              font=M5.Widgets.FONTS.DejaVu72)
        self.stack.push(ColumnLayout(
            Frame(self.display),
            Keyboard("times", on_selected=self.add_key)
        ))

    def add_key(self, key):
        if key.isdigit():
            if self.num == float("inf"): self.num = 0
            self.num = int(str(self.num) + key)
        elif key == "del":
            if self.num == float("inf"): self.num = 0
            elif self.num < 10: self.num = 0
            else: self.num = int(str(self.num)[:-1])
        elif key == "inf":
            self.num = float("inf")
        elif key == "ok":
            self.text = self.numstring()
            self.stack.pop()
            if self.on_selected: self.on_selected(self.num)
            return
        self.display.text = self.numstring()
        self.display.draw()

class NumberPicker(Button):

    drawEpdMode = M5.Lcd.EPDMode.EPD_QUALITY

    def __init__(self, stack, num, on_selected=None, **kwargs):
        self.num, self.on_selected, self.stack = num, on_selected, stack
        super().__init__(self.numstring(), **kwargs, on_up=self.open_dialog)

    def numstring(self):
        return str(self.num)

    def open_dialog(self):
        self.display = Button(self.numstring(), active=False, pressed=True,
                              font=M5.Widgets.FONTS.DejaVu72)
        self.stack.push(ColumnLayout(
            Frame(self.display),
            Keyboard("times", on_selected=self.add_key)
        ))

    def add_key(self, key):
        if key.isdigit():
            self.num = int(str(self.num) + key)
        elif key == "del":
            if self.num < 10: self.num = 0
            else: self.num = int(str(self.num)[:-1])
        elif key == "ok":
            self.text = self.numstring()
            self.stack.pop()
            if self.on_selected: self.on_selected(self.num)
            return
        self.display.text = self.numstring()
        self.display.draw()

class TimePicker(Button):

    drawEpdMode = M5.Lcd.EPDMode.EPD_QUALITY

    def __init__(self, stack, val, on_selected=None, **kwargs):
        self.val, self.on_selected, self.stack = val, on_selected, stack
        super().__init__(self.timestring(), **kwargs, on_up=self.open_dialog)

    def timestring(self):
        minutes, _ = divmod(self.val.seconds, 60)
        hours, minutes = divmod(minutes, 60)
        return "{:02d}:{:02d}".format(hours, minutes)

    def open_dialog(self):
        minutes, _ = divmod(self.val.seconds, 60)
        hours, minutes = divmod(minutes, 60)
        self.buf = "{:02d}{:02d}".format(hours, minutes)
        self.display = Button(self.formatted(), active=False, pressed=True,
                              font=M5.Widgets.FONTS.DejaVu72)
        self.stack.push(ColumnLayout(
            Frame(self.display),
            Keyboard("num", on_selected=self.add_key)
        ))

    def formatted(self):
        s = "{:0>4}".format(self.buf)
        return f"{s[:2]}:{s[2:]}"

    def add_key(self, key):
        if key.isdigit():
            self.buf = (self.buf + key)[-4:]
        elif key == "del":
            self.buf = self.buf[:-1]
        elif key == "ok":
            s = "{:0>4}".format(self.buf)
            h, m = int(s[:2]), int(s[2:])
            if h < 24 and m < 60:
                self.val = timedelta(hours=h, minutes=m)
                self.text = self.timestring()
                self.stack.pop()
                if self.on_selected: self.on_selected(self.val)
                return
        self.display.text = self.formatted()
        self.display.draw()

class DatePicker(Button):

    def __init__(self, stack, date, on_selected=None, unselectable=True, **kwargs):
        self.stack, self.date = stack, date
        self.on_selected, self.unselectable = on_selected, unselectable
        super().__init__(self.datestring(), **kwargs, on_up=self.open_dialog)

    def datestring(self):
        if self.date is None: return "None"
        months = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
                  "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        return f"{self.date.day} {months[self.date.month]} '{str(self.date.year)[-2:]}"

    def open_dialog(self):
        self.stack.push(Dialog(ColumnLayout(
            Calendar(self.date, on_selected=self.got_date, height=5),
            (RowLayout(
                Button("No Date", pressed=(self.date is None),
                       on_up=lambda: self.got_date(None)),
                Button("Close", on_up=self.stack.pop)
            ) if self.unselectable else Button("Close", on_up=self.stack.pop)),
            width=int(M5.Lcd.width() * 0.8),
            height=int(M5.Lcd.height() * 0.6)
        )))

    def got_date(self, date):
        self.date = date
        self.text = self.datestring()
        self.stack.pop()
        if self.on_selected: self.on_selected(date)

class MultiPicker(Button):

    def __init__(self, stack, options, text, on_selected=None, **kwargs):
        self.stack, self.options, self.on_selected = stack, options, on_selected
        super().__init__(text, on_up=self.open_dialog, **kwargs)

    def got_option(self, option):
        self.text = option
        self.stack.pop()
        if self.on_selected: self.on_selected(option)

    def open_dialog(self):
        self.stack.push(Dialog(ColumnLayout(
            *[Button(t, on_up=lambda t=t: self.got_option(t),
                     pressed=(t==self.text)) for t in self.options],
            width=int(M5.Lcd.width() * 0.8), height=75 * len(self.options)
        )))

class TextPicker(Button):

    drawEpdMode = M5.Lcd.EPDMode.EPD_QUALITY

    def __init__(self, stack, val, on_selected=None, reset=False, **kwargs):
        self.val, self.on_selected, self.stack, self.reset = val, on_selected, stack, reset
        super().__init__(self.val, on_up=self.open_dialog, **kwargs)

    def open_dialog(self):
        self.buf = "" if self.reset else self.val
        self.display = Button(self.buf, active=False, pressed=True, left_align=True)
        self.keyboard = Keyboard("lower" if self.buf else "upper", on_selected=self.add_key, height=3)
        self.stack.push(ColumnLayout(
            Spacer(height=2),
            Frame(self.display),
            self.keyboard
        ))

    def add_key(self, key):
        if key == "del":
            self.buf = self.buf[:-1]
        elif key == "ok":
            self.val = self.buf
            if not self.reset: self.text = self.val
            self.pressed = True
            self.stack.pop()
            if self.on_selected: self.on_selected(self.val)
            return
        elif key not in ("up", "dn", "123", "abc"):
            self.buf += key
            if len(self.buf) == 1 and key.isupper():
                self.keyboard.set_keyboard(self.keyboard.lower)

        self.display.text = self.buf
        self.display.draw()

class LiveButton(Button):

    def __init__(self, el, refresh=30, **kwargs):
        self.el = el
        self.last_refresh, self.refresh = datetime.now(), timedelta(seconds=refresh)
        super().__init__(el(), **kwargs)

    def tick(self):
        now = datetime.now()
        if now - self.last_refresh < self.refresh:
            return
        self.last_refresh = now
        text = self.el()
        if text != self.text:
            self.text = text
            self.draw()

class App(Stack):

    drawEpdMode = M5.Lcd.EPDMode.EPD_QUALITY

    def __init__(self):
        super().__init__(x=0, y=0, width=M5.Lcd.width(), height=M5.Lcd.height())

    def update(self):
        if M5.Touch.getCount() > 0 and not self.pressed:
            x, y, _, _ = M5.Touch.getTouchPointRaw()
            self.on_pressed(x, y)
        if M5.Touch.getCount() == 0 and self.pressed:
            self.on_release()
        self.tick()
        CANVAS.commit()

    def paint(self, canvas):
        canvas.fillScreen(WHITE)

class ScreenSaver(Layout):

    def __init__(self, app, *args, **kwargs):
        self.app, self.last_touch = app, None
        self.last_beep = None
        self.opened_at = datetime.now()
        super().__init__(*args, **kwargs)

    def on_pressed(self, x, y):
        if self.last_touch:
            time = datetime.now() - self.last_touch[0]
            dist = min(abs(x - self.last_touch[1][0]), abs(y - self.last_touch[1][1]))
            if time < timedelta(seconds=0.7) and dist < 10:
                self.app.pop()
                return
        self.last_touch = (datetime.now(), (x, y))

    def relayout(self):
        child = self.children[0]
        child.x, child.y = self.x, self.y
        child.width, child.height = self.width, self.height

    def tick(self):
        now = datetime.now()
        if now > self.app.schedule.time:
            if (not self.last_beep) or (now - self.last_beep > timedelta(seconds=1)):
                M5.Speaker.setVolumePercentage(1)
                M5.Speaker.tone(int(4000 + random.random() * 1000), 100)
                self.last_beep = now
        elif now - self.opened_at > timedelta(seconds=10):
            self.app.shutdown()
