import sys
from unittest.mock import MagicMock

class FakeNumba:
    def jit(self, *args, **kwargs):
        def decorator(f):
            return f
        if len(args) == 1 and callable(args[0]):
            return args[0]
        return decorator
    
    def vectorize(self, *args, **kwargs):
        def decorator(f):
            return f
        return decorator
        
    def guvectorize(self, *args, **kwargs):
        def decorator(f):
            return f
        return decorator
        
    def cfunc(self, *args, **kwargs):
        def decorator(f):
            return f
        return decorator
        
    def stencil(self, *args, **kwargs):
        def decorator(f):
            return f
        if len(args) == 1 and callable(args[0]):
            return args[0]
        return decorator
        
    njit = jit
    extending = MagicMock()
    core = MagicMock()
    types = MagicMock()

# Mock the main module
fake_numba = FakeNumba()
sys.modules['numba'] = fake_numba

# Mock submodules that librosa might try to import directly
sys.modules['numba.core'] = fake_numba.core
sys.modules['numba.core.types'] = fake_numba.core
sys.modules['numba.core.extending'] = fake_numba.extending
sys.modules['numba.types'] = fake_numba.types
sys.modules['numba.extending'] = fake_numba.extending
sys.modules['numba.experimental'] = MagicMock()
sys.modules['numba.experimental.jitclass'] = MagicMock()
