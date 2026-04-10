from datetime import datetime, timedelta

class TrackedValue:

    def __init__(self, value, rate, suffix, creation=None, edit=None):
        self.value, self.rate, self.suffix = value, rate, suffix
        self.creation = creation or datetime.now()
        self.edit = edit or datetime.now()

    def change(self, by):
        self.value += by
        self.edit = datetime.now()

    def save(self):
        return {"value": self.value, "rate": self.rate, "suffix": self.suffix,
                "creation": self.creation.isoformat(),
                "edit": self.edit.isoformat()}

    @property
    def balance(self):
        return round(self.value + self.rate * (datetime.now() - self.creation) / timedelta(days=1))

    def __str__(self):
        return str(self.balance) + self.suffix

    @classmethod
    def load(self, data):

        # TODO remove
        if "edit" not in data:
            data["edit"] = datetime.now().isoformat()

        return TrackedValue(data["value"], data["rate"], data["suffix"],
                            datetime.fromisoformat(data["creation"]),
                            datetime.fromisoformat(data["edit"]))
