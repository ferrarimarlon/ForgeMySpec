// The approval rule: when a requirement counts as approved by the user.
// The contract below is what the user approved in the form of R12; the body is held to it by Dafny.

datatype State = Waiting | Stale | Rejected | Approved

// One message the user sent about the requirement: the form hash typed in it, and whether it says "errado".
datatype Message = Message(hash: string, wrong: bool)

function Decide(current: string, said: seq<Message>): State
  ensures |said| == 0 ==> Decide(current, said) == Waiting
  ensures |said| > 0 && said[|said| - 1].hash != current ==> Decide(current, said) == Stale
  ensures |said| > 0 && said[|said| - 1] == Message(current, true) ==> Decide(current, said) == Rejected
  ensures Decide(current, said) == Approved <==> |said| > 0 && said[|said| - 1] == Message(current, false)
{
  if |said| == 0 then Waiting
  else
    var last := said[|said| - 1];
    if last.hash != current then Stale
    else if last.wrong then Rejected
    else Approved
}
