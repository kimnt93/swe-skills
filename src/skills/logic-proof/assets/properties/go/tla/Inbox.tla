------------------------------- MODULE Inbox -------------------------------
(* The model of inbox/inbox.go: consumers of one Kafka partition apply its    *)
(* messages to PostgreSQL. A transaction is one action. A consumer can die,   *)
(* or lose the partition, between any two actions.                            *)
EXTENDS Naturals, Sequences

CONSTANTS
  Consumers, First,  \* First has the partition at the start
  Topic,             \* the ID of the message at each offset; an ID may come twice
  MaxCrash, MaxMove,
  (* The protections. TRUE is the code; the gate switches each one off. *)
  Dedupe,            \* Handle: Remember the message's ID and skip it when it is known
  SaveFirst,         \* Handle: save the effect, then commit the offset
  OneStep            \* Handle: Remember and Add are in one transaction

VARIABLES
  committed,         \* how many offsets are committed
  owner,             \* the consumer that has the partition
  known,             \* the IDs in the table with the unique key
  applied,           \* ID -> the consumers whose effect was saved, one entry each time
  at,                \* consumer -> idle, read, looked, saved, committed
  offset,            \* consumer -> the offset it works on
  fresh,             \* consumer -> what it saw when it looked (only when OneStep is off)
  crashes, moves

vars == <<committed, owner, known, applied, at, offset, fresh, crashes, moves>>
Ids == {Topic[n] : n \in 1..Len(Topic)}

Init ==
  /\ committed = 0 /\ owner = First /\ known = {}
  /\ applied = [id \in Ids |-> <<>>]
  /\ at = [c \in Consumers |-> "idle"]
  /\ offset = [c \in Consumers |-> 0]
  /\ fresh = [c \in Consumers |-> FALSE]
  /\ crashes = 0 /\ moves = 0

Id(c) == Topic[offset[c]]
Go(c, next) ==
  /\ at' = [at EXCEPT ![c] = next]
  /\ offset' = IF next = "idle" THEN [offset EXCEPT ![c] = 0] ELSE offset

(* The broker delivers the first message that is not committed. *)
Read(c) ==
  /\ owner = c /\ at[c] = "idle" /\ committed < Len(Topic)
  /\ at' = [at EXCEPT ![c] = "read"]
  /\ offset' = [offset EXCEPT ![c] = committed + 1]
  /\ UNCHANGED <<committed, owner, known, applied, fresh, crashes, moves>>

MaySave(c) == at[c] = IF SaveFirst THEN "read" ELSE "committed"
Effect(c, isNew) ==
  /\ applied' = IF isNew THEN [applied EXCEPT ![Id(c)] = Append(@, c)] ELSE applied
  /\ known' = known \cup {Id(c)}
IsNew(c) == Dedupe => Id(c) \notin known

Whole(c) ==
  /\ MaySave(c)
  /\ Effect(c, IsNew(c))
  /\ Go(c, IF SaveFirst THEN "saved" ELSE "idle")
  /\ UNCHANGED <<committed, owner, fresh, crashes, moves>>

(* The same work in two transactions. *)
Look(c) ==
  /\ MaySave(c) /\ fresh' = [fresh EXCEPT ![c] = IsNew(c)]
  /\ Go(c, "looked")
  /\ UNCHANGED <<committed, owner, known, applied, crashes, moves>>
Write(c) ==
  /\ at[c] = "looked" /\ Effect(c, fresh[c])
  /\ fresh' = [fresh EXCEPT ![c] = FALSE]
  /\ Go(c, IF SaveFirst THEN "saved" ELSE "idle")
  /\ UNCHANGED <<committed, owner, crashes, moves>>

(* inbox/inbox.go:Handle, the call of Store.InTx *)
Save(c) == IF OneStep THEN Whole(c) ELSE Look(c) \/ Write(c)

(* inbox/inbox.go:Handle, the call of Offsets.Commit; the broker refuses a consumer that lost the partition. *)
Commit(c) ==
  /\ at[c] = IF SaveFirst THEN "saved" ELSE "read"
  /\ committed' = IF owner = c THEN offset[c] ELSE committed
  /\ Go(c, IF SaveFirst \/ owner # c THEN "idle" ELSE "committed")
  /\ UNCHANGED <<owner, known, applied, fresh, crashes, moves>>

(* A consumer dies or gives up with an error. It reads again from the committed offset. *)
Crash(c) ==
  /\ at[c] # "idle" /\ crashes < MaxCrash /\ crashes' = crashes + 1
  /\ Go(c, "idle") /\ fresh' = [fresh EXCEPT ![c] = FALSE]
  /\ UNCHANGED <<committed, owner, known, applied, moves>>

(* A rebalance: the old owner may still be in the middle of a message. *)
Move(c) ==
  /\ owner # c /\ at[c] = "idle" /\ moves < MaxMove /\ moves' = moves + 1
  /\ owner' = c
  /\ UNCHANGED <<committed, known, applied, at, offset, fresh, crashes>>

Handling(c) == Read(c) \/ Save(c) \/ Commit(c)
Next ==
  \/ \E c \in Consumers : Read(c)
  \/ \E c \in Consumers : Save(c)
  \/ \E c \in Consumers : Commit(c)
  \/ \E c \in Consumers : Crash(c)
  \/ \E c \in Consumers : Move(c)

Fair == \A c \in Consumers : WF_vars(Handling(c))
Spec == Init /\ [][Next]_vars /\ Fair
=============================================================================
