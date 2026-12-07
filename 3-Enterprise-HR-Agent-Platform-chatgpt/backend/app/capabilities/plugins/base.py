from abc import ABC, abstractmethod
class HRPlugin(ABC):
    plugin_id: str
    @abstractmethod
    def health(self) -> dict: ...
    @abstractmethod
    def execute(self, action: str, payload: dict) -> dict: ...

class DemoCalendarPlugin(HRPlugin):
    plugin_id = "demo-calendar"
    def health(self): return {"status":"mock","connected":False}
    def execute(self, action, payload):
        return {"plugin":self.plugin_id,"action":action,"status":"simulated","payload":payload}
