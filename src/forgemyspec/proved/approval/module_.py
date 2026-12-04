import sys
from typing import Callable, Any, TypeVar, NamedTuple
from math import floor
from itertools import count

import module_ as module_
import _dafny as _dafny
import System_ as System_

# Module: module_

class default__:
    def  __init__(self):
        pass

    @staticmethod
    def Decide(current, said):
        if (len(said)) == (0):
            return State_Waiting()
        elif True:
            d_0_last_ = (said)[(len(said)) - (1)]
            if ((d_0_last_).hash_) != (current):
                return State_Stale()
            elif (d_0_last_).wrong:
                return State_Rejected()
            elif True:
                return State_Approved()


class State:
    @_dafny.classproperty
    def AllSingletonConstructors(cls):
        return [State_Waiting(), State_Stale(), State_Rejected(), State_Approved()]
    @classmethod
    def default(cls, ):
        return lambda: State_Waiting()
    def __ne__(self, __o: object) -> bool:
        return not self.__eq__(__o)
    @property
    def is_Waiting(self) -> bool:
        return isinstance(self, State_Waiting)
    @property
    def is_Stale(self) -> bool:
        return isinstance(self, State_Stale)
    @property
    def is_Rejected(self) -> bool:
        return isinstance(self, State_Rejected)
    @property
    def is_Approved(self) -> bool:
        return isinstance(self, State_Approved)

class State_Waiting(State, NamedTuple('Waiting', [])):
    def __dafnystr__(self) -> str:
        return f'State.Waiting'
    def __eq__(self, __o: object) -> bool:
        return isinstance(__o, State_Waiting)
    def __hash__(self) -> int:
        return super().__hash__()

class State_Stale(State, NamedTuple('Stale', [])):
    def __dafnystr__(self) -> str:
        return f'State.Stale'
    def __eq__(self, __o: object) -> bool:
        return isinstance(__o, State_Stale)
    def __hash__(self) -> int:
        return super().__hash__()

class State_Rejected(State, NamedTuple('Rejected', [])):
    def __dafnystr__(self) -> str:
        return f'State.Rejected'
    def __eq__(self, __o: object) -> bool:
        return isinstance(__o, State_Rejected)
    def __hash__(self) -> int:
        return super().__hash__()

class State_Approved(State, NamedTuple('Approved', [])):
    def __dafnystr__(self) -> str:
        return f'State.Approved'
    def __eq__(self, __o: object) -> bool:
        return isinstance(__o, State_Approved)
    def __hash__(self) -> int:
        return super().__hash__()


class Message:
    @classmethod
    def default(cls, ):
        return lambda: Message_Message(_dafny.SeqWithoutIsStrInference(map(_dafny.CodePoint, "")), False)
    def __ne__(self, __o: object) -> bool:
        return not self.__eq__(__o)
    @property
    def is_Message(self) -> bool:
        return isinstance(self, Message_Message)

class Message_Message(Message, NamedTuple('Message', [('hash_', Any), ('wrong', Any)])):
    def __dafnystr__(self) -> str:
        return f'Message.Message({self.hash_.VerbatimString(True)}, {_dafny.string_of(self.wrong)})'
    def __eq__(self, __o: object) -> bool:
        return isinstance(__o, Message_Message) and self.hash_ == __o.hash_ and self.wrong == __o.wrong
    def __hash__(self) -> int:
        return super().__hash__()

