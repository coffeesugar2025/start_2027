class CheckpointStore:
    """Interface-shaped in-memory checkpoint adapter for tests and local demo."""
    def __init__(self): self._items={}
    def save(self, thread_id: str, state: dict): self._items[thread_id]=dict(state)
    def load(self, thread_id: str): return self._items.get(thread_id)
    def delete(self, thread_id: str): self._items.pop(thread_id,None)
checkpoint_store=CheckpointStore()
