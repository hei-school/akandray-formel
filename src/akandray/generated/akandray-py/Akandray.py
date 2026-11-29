import sys
from typing import Callable, Any, TypeVar, NamedTuple
from math import floor
from itertools import count

import module_ as module_
import _dafny as _dafny
import System_ as System_

# Module: Akandray

class default__:
    def  __init__(self):
        pass

    @staticmethod
    def Distinct(s):
        def lambda0_(forall_var_0_):
            def lambda1_(forall_var_1_):
                d_1_j_: int = forall_var_1_
                return not (((((0) <= (d_0_i_)) and ((d_0_i_) < (len(s)))) and (((0) <= (d_1_j_)) and ((d_1_j_) < (len(s))))) and ((d_0_i_) != (d_1_j_))) or (((s)[d_0_i_]) != ((s)[d_1_j_]))

            d_0_i_: int = forall_var_0_
            return _dafny.quantifier(_dafny.IntegerRange(0, len(s)), True, lambda1_)

        return _dafny.quantifier(_dafny.IntegerRange(0, len(s)), True, lambda0_)

    @staticmethod
    def Count(s, x):
        d_0___accumulator_ = 0
        while True:
            with _dafny.label():
                if (len(s)) == (0):
                    return (0) + (d_0___accumulator_)
                elif True:
                    d_0___accumulator_ = ((1 if ((s)[(len(s)) - (1)]) == (x) else 0)) + (d_0___accumulator_)
                    in0_ = _dafny.SeqWithoutIsStrInference((s)[:(len(s)) - (1):])
                    in1_ = x
                    s = in0_
                    x = in1_
                    raise _dafny.TailCall()
                break

    @staticmethod
    def ValidN(n):
        return ((5) <= (n)) and ((n) <= (10))

    @staticmethod
    def Fee(gross, n):
        return _dafny.euclidian_division((gross) * (n), 100)

    @staticmethod
    def SumAmounts(cs):
        d_0___accumulator_ = 0
        while True:
            with _dafny.label():
                if (len(cs)) == (0):
                    return (0) + (d_0___accumulator_)
                elif True:
                    d_0___accumulator_ = (((cs)[(len(cs)) - (1)]).amount) + (d_0___accumulator_)
                    in0_ = _dafny.SeqWithoutIsStrInference((cs)[:(len(cs)) - (1):])
                    cs = in0_
                    raise _dafny.TailCall()
                break

    @staticmethod
    def Pot(cs, k):
        d_0___accumulator_ = 0
        while True:
            with _dafny.label():
                if (len(cs)) == (0):
                    return (0) + (d_0___accumulator_)
                elif True:
                    d_0___accumulator_ = ((((cs)[(len(cs)) - (1)]).amount if (((cs)[(len(cs)) - (1)]).round_) == (k) else 0)) + (d_0___accumulator_)
                    in0_ = _dafny.SeqWithoutIsStrInference((cs)[:(len(cs)) - (1):])
                    in1_ = k
                    cs = in0_
                    k = in1_
                    raise _dafny.TailCall()
                break

    @staticmethod
    def SumGross(ps):
        d_0___accumulator_ = 0
        while True:
            with _dafny.label():
                if (len(ps)) == (0):
                    return (0) + (d_0___accumulator_)
                elif True:
                    d_0___accumulator_ = (((ps)[(len(ps)) - (1)]).gross) + (d_0___accumulator_)
                    in0_ = _dafny.SeqWithoutIsStrInference((ps)[:(len(ps)) - (1):])
                    ps = in0_
                    raise _dafny.TailCall()
                break

    @staticmethod
    def SumNetPlusFee(ps):
        if (len(ps)) == (0):
            return 0
        elif True:
            return ((default__.SumNetPlusFee(_dafny.SeqWithoutIsStrInference((ps)[:(len(ps)) - (1):]))) + (((ps)[(len(ps)) - (1)]).net)) + (((ps)[(len(ps)) - (1)]).fee)

    @staticmethod
    def Beneficiaries(ps):
        d_0___accumulator_ = _dafny.SeqWithoutIsStrInference([])
        while True:
            with _dafny.label():
                if (len(ps)) == (0):
                    return (_dafny.SeqWithoutIsStrInference([])) + (d_0___accumulator_)
                elif True:
                    d_0___accumulator_ = (_dafny.SeqWithoutIsStrInference([((ps)[(len(ps)) - (1)]).beneficiary])) + (d_0___accumulator_)
                    in0_ = _dafny.SeqWithoutIsStrInference((ps)[:(len(ps)) - (1):])
                    ps = in0_
                    raise _dafny.TailCall()
                break

    @staticmethod
    def OpenRound(L):
        return (len((L).payouts)) + (1)

    @staticmethod
    def RefCredited(cs, ref):
        def lambda0_(exists_var_0_):
            d_0_i_: int = exists_var_0_
            return (((0) <= (d_0_i_)) and ((d_0_i_) < (len(cs)))) and ((((cs)[d_0_i_]).ref) == (ref))

        return _dafny.quantifier(_dafny.IntegerRange(0, len(cs)), False, lambda0_)

    @staticmethod
    def Valid(L):
        def lambda0_(forall_var_0_):
            d_0_i_: int = forall_var_0_
            return not (((0) <= (d_0_i_)) and ((d_0_i_) < (len((L).credits)))) or ((((((L).credits)[d_0_i_]).member) in ((L).members)) and (((1) <= ((((L).credits)[d_0_i_]).round_)) and (((((L).credits)[d_0_i_]).round_) <= (default__.OpenRound(L)))))

        def lambda1_(forall_var_1_):
            def lambda2_(forall_var_2_):
                d_2_j_: int = forall_var_2_
                return not (((((0) <= (d_1_i_)) and ((d_1_i_) < (len((L).credits)))) and (((0) <= (d_2_j_)) and ((d_2_j_) < (len((L).credits))))) and ((d_1_i_) != (d_2_j_))) or (((((L).credits)[d_1_i_]).ref) != ((((L).credits)[d_2_j_]).ref))

            d_1_i_: int = forall_var_1_
            return _dafny.quantifier(_dafny.IntegerRange(0, len((L).credits)), True, lambda2_)

        def lambda3_(forall_var_3_):
            d_3_i_: int = forall_var_3_
            return not (((0) <= (d_3_i_)) and ((d_3_i_) < (len((L).payouts)))) or (((((((((L).payouts)[d_3_i_]).round_) == ((d_3_i_) + (1))) and (((((L).payouts)[d_3_i_]).gross) == (default__.Pot((L).credits, (d_3_i_) + (1))))) and (((((L).payouts)[d_3_i_]).fee) == (default__.Fee((((L).payouts)[d_3_i_]).gross, (L).n)))) and ((((((L).payouts)[d_3_i_]).net) + ((((L).payouts)[d_3_i_]).fee)) == ((((L).payouts)[d_3_i_]).gross))) and (((((L).payouts)[d_3_i_]).beneficiary) in ((L).members)))

        return (((((((default__.ValidN((L).n)) and ((len((L).members)) == ((L).n))) and (default__.Distinct((L).members))) and ((len((L).payouts)) <= ((L).n))) and (_dafny.quantifier(_dafny.IntegerRange(0, len((L).credits)), True, lambda0_))) and (_dafny.quantifier(_dafny.IntegerRange(0, len((L).credits)), True, lambda1_))) and (_dafny.quantifier(_dafny.IntegerRange(0, len((L).payouts)), True, lambda3_))) and (default__.Distinct(default__.Beneficiaries((L).payouts)))

    @staticmethod
    def SumPots(cs, m):
        d_0___accumulator_ = 0
        while True:
            with _dafny.label():
                if (m) == (0):
                    return (0) + (d_0___accumulator_)
                elif True:
                    d_0___accumulator_ = (default__.Pot(cs, m)) + (d_0___accumulator_)
                    in0_ = cs
                    in1_ = (m) - (1)
                    cs = in0_
                    m = in1_
                    raise _dafny.TailCall()
                break

    @staticmethod
    def CreditRound(L):
        return default__.OpenRound(L)

    @staticmethod
    def TryCredit(L, ref, member, amount, paidAt):
        pat_let_tv0_ = L
        pat_let_tv1_ = ref
        pat_let_tv2_ = member
        pat_let_tv3_ = amount
        pat_let_tv4_ = L
        pat_let_tv5_ = paidAt
        if ((not(default__.Valid(L))) or ((member) not in ((L).members))) or ((amount) == (0)):
            return Option_None()
        elif default__.RefCredited((L).credits, ref):
            return Option_Some(L)
        elif True:
            def iife0_(_pat_let0_0):
                def iife1_(d_0_dt__update__tmp_h0_):
                    def iife2_(_pat_let1_0):
                        def iife3_(d_1_dt__update_hcredits_h0_):
                            return Ledger_Ledger((d_0_dt__update__tmp_h0_).n, (d_0_dt__update__tmp_h0_).members, d_1_dt__update_hcredits_h0_, (d_0_dt__update__tmp_h0_).payouts)
                        return iife3_(_pat_let1_0)
                    return iife2_(((pat_let_tv0_).credits) + (_dafny.SeqWithoutIsStrInference([Credit_Credit(pat_let_tv1_, pat_let_tv2_, pat_let_tv3_, default__.OpenRound(pat_let_tv4_), pat_let_tv5_)])))
                return iife1_(_pat_let0_0)
            return Option_Some(iife0_(L))

    @staticmethod
    def Remaining(members, done):
        d_0___accumulator_ = _dafny.SeqWithoutIsStrInference([])
        while True:
            with _dafny.label():
                if (len(members)) == (0):
                    return (_dafny.SeqWithoutIsStrInference([])) + (d_0___accumulator_)
                elif True:
                    d_0___accumulator_ = ((_dafny.SeqWithoutIsStrInference([]) if ((members)[(len(members)) - (1)]) in (done) else _dafny.SeqWithoutIsStrInference([(members)[(len(members)) - (1)]]))) + (d_0___accumulator_)
                    in0_ = _dafny.SeqWithoutIsStrInference((members)[:(len(members)) - (1):])
                    in1_ = done
                    members = in0_
                    done = in1_
                    raise _dafny.TailCall()
                break

    @staticmethod
    def DrawIndex(seed, count):
        return _dafny.euclidian_modulus(seed, count)

    @staticmethod
    def TryPayout(L, seed):
        pat_let_tv0_ = L
        if (not(default__.Valid(L))) or ((len((L).payouts)) >= ((L).n)):
            return Option_None()
        elif True:
            d_0_rem_ = default__.Remaining((L).members, default__.Beneficiaries((L).payouts))
            if (len(d_0_rem_)) == (0):
                return Option_None()
            elif True:
                d_1_k_ = default__.OpenRound(L)
                d_2_gross_ = default__.Pot((L).credits, d_1_k_)
                d_3_fee_ = default__.Fee(d_2_gross_, (L).n)
                d_4_b_ = (d_0_rem_)[default__.DrawIndex(seed, len(d_0_rem_))]
                def iife0_(_pat_let2_0):
                    def iife1_(d_5_dt__update__tmp_h0_):
                        def iife2_(_pat_let3_0):
                            def iife3_(d_6_dt__update_hpayouts_h0_):
                                return Ledger_Ledger((d_5_dt__update__tmp_h0_).n, (d_5_dt__update__tmp_h0_).members, (d_5_dt__update__tmp_h0_).credits, d_6_dt__update_hpayouts_h0_)
                            return iife3_(_pat_let3_0)
                        return iife2_(((pat_let_tv0_).payouts) + (_dafny.SeqWithoutIsStrInference([Payout_Payout(d_1_k_, d_4_b_, d_2_gross_, d_3_fee_, (d_2_gross_) - (d_3_fee_))])))
                    return iife1_(_pat_let2_0)
                return Option_Some(iife0_(L))

    @staticmethod
    def RefundsDue(L):
        if (len((L).payouts)) < ((L).n):
            return _dafny.SeqWithoutIsStrInference([])
        elif True:
            return default__.FilterRound((L).credits, ((L).n) + (1))

    @staticmethod
    def FilterRound(cs, k):
        d_0___accumulator_ = _dafny.SeqWithoutIsStrInference([])
        while True:
            with _dafny.label():
                if (len(cs)) == (0):
                    return (_dafny.SeqWithoutIsStrInference([])) + (d_0___accumulator_)
                elif True:
                    d_0___accumulator_ = ((_dafny.SeqWithoutIsStrInference([(cs)[(len(cs)) - (1)]]) if (((cs)[(len(cs)) - (1)]).round_) == (k) else _dafny.SeqWithoutIsStrInference([]))) + (d_0___accumulator_)
                    in0_ = _dafny.SeqWithoutIsStrInference((cs)[:(len(cs)) - (1):])
                    in1_ = k
                    cs = in0_
                    k = in1_
                    raise _dafny.TailCall()
                break

    @staticmethod
    def PaidBy(cs, m, d):
        d_0___accumulator_ = 0
        while True:
            with _dafny.label():
                if (len(cs)) == (0):
                    return (0) + (d_0___accumulator_)
                elif True:
                    d_0___accumulator_ = ((((cs)[(len(cs)) - (1)]).amount if ((((cs)[(len(cs)) - (1)]).member) == (m)) and ((((cs)[(len(cs)) - (1)]).paidAt) <= (d)) else 0)) + (d_0___accumulator_)
                    in0_ = _dafny.SeqWithoutIsStrInference((cs)[:(len(cs)) - (1):])
                    in1_ = m
                    in2_ = d
                    cs = in0_
                    m = in1_
                    d = in2_
                    raise _dafny.TailCall()
                break

    @staticmethod
    def Due(k, minAmount):
        return (k) * (minAmount)

    @staticmethod
    def Late(cs, m, k, deadline, minAmount):
        return (default__.PaidBy(cs, m, deadline)) < (default__.Due(k, minAmount))

    @staticmethod
    def Shortfall(cs, m, k, deadline, minAmount):
        d_0_paid_ = default__.PaidBy(cs, m, deadline)
        if (d_0_paid_) < (default__.Due(k, minAmount)):
            return (default__.Due(k, minAmount)) - (d_0_paid_)
        elif True:
            return 0


class Option:
    @classmethod
    def default(cls, ):
        return lambda: Option_None()
    def __ne__(self, __o: object) -> bool:
        return not self.__eq__(__o)
    @property
    def is_None(self) -> bool:
        return isinstance(self, Option_None)
    @property
    def is_Some(self) -> bool:
        return isinstance(self, Option_Some)

class Option_None(Option, NamedTuple('None_', [])):
    def __dafnystr__(self) -> str:
        return f'Akandray.Option.None'
    def __eq__(self, __o: object) -> bool:
        return isinstance(__o, Option_None)
    def __hash__(self) -> int:
        return super().__hash__()

class Option_Some(Option, NamedTuple('Some', [('value', Any)])):
    def __dafnystr__(self) -> str:
        return f'Akandray.Option.Some({_dafny.string_of(self.value)})'
    def __eq__(self, __o: object) -> bool:
        return isinstance(__o, Option_Some) and self.value == __o.value
    def __hash__(self) -> int:
        return super().__hash__()


class Credit:
    @classmethod
    def default(cls, ):
        return lambda: Credit_Credit(int(0), int(0), int(0), int(0), int(0))
    def __ne__(self, __o: object) -> bool:
        return not self.__eq__(__o)
    @property
    def is_Credit(self) -> bool:
        return isinstance(self, Credit_Credit)

class Credit_Credit(Credit, NamedTuple('Credit', [('ref', Any), ('member', Any), ('amount', Any), ('round_', Any), ('paidAt', Any)])):
    def __dafnystr__(self) -> str:
        return f'Akandray.Credit.Credit({_dafny.string_of(self.ref)}, {_dafny.string_of(self.member)}, {_dafny.string_of(self.amount)}, {_dafny.string_of(self.round_)}, {_dafny.string_of(self.paidAt)})'
    def __eq__(self, __o: object) -> bool:
        return isinstance(__o, Credit_Credit) and self.ref == __o.ref and self.member == __o.member and self.amount == __o.amount and self.round_ == __o.round_ and self.paidAt == __o.paidAt
    def __hash__(self) -> int:
        return super().__hash__()


class Payout:
    @classmethod
    def default(cls, ):
        return lambda: Payout_Payout(int(0), int(0), int(0), int(0), int(0))
    def __ne__(self, __o: object) -> bool:
        return not self.__eq__(__o)
    @property
    def is_Payout(self) -> bool:
        return isinstance(self, Payout_Payout)

class Payout_Payout(Payout, NamedTuple('Payout', [('round_', Any), ('beneficiary', Any), ('gross', Any), ('fee', Any), ('net', Any)])):
    def __dafnystr__(self) -> str:
        return f'Akandray.Payout.Payout({_dafny.string_of(self.round_)}, {_dafny.string_of(self.beneficiary)}, {_dafny.string_of(self.gross)}, {_dafny.string_of(self.fee)}, {_dafny.string_of(self.net)})'
    def __eq__(self, __o: object) -> bool:
        return isinstance(__o, Payout_Payout) and self.round_ == __o.round_ and self.beneficiary == __o.beneficiary and self.gross == __o.gross and self.fee == __o.fee and self.net == __o.net
    def __hash__(self) -> int:
        return super().__hash__()


class Ledger:
    @classmethod
    def default(cls, ):
        return lambda: Ledger_Ledger(int(0), _dafny.Seq({}), _dafny.Seq({}), _dafny.Seq({}))
    def __ne__(self, __o: object) -> bool:
        return not self.__eq__(__o)
    @property
    def is_Ledger(self) -> bool:
        return isinstance(self, Ledger_Ledger)

class Ledger_Ledger(Ledger, NamedTuple('Ledger', [('n', Any), ('members', Any), ('credits', Any), ('payouts', Any)])):
    def __dafnystr__(self) -> str:
        return f'Akandray.Ledger.Ledger({_dafny.string_of(self.n)}, {_dafny.string_of(self.members)}, {_dafny.string_of(self.credits)}, {_dafny.string_of(self.payouts)})'
    def __eq__(self, __o: object) -> bool:
        return isinstance(__o, Ledger_Ledger) and self.n == __o.n and self.members == __o.members and self.credits == __o.credits and self.payouts == __o.payouts
    def __hash__(self) -> int:
        return super().__hash__()

