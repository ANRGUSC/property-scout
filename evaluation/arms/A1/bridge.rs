// Option bits: 0 absent, 1 false, 2 true.
mod protocol { include!(env!("TRANSITION_RS")); }
use protocol::*;
fn opt(v: u32) -> Option<bool> {
    match v & 3 {0 => None, 1 => Some(false), 2 => Some(true), _ => unreachable!()}
}
fn bits(v: Option<bool>) -> u32 { v.map_or(0, |x| 1 + x as u32) }

#[no_mangle]
pub extern "C" fn invoke(id:u8, willing:u8, raw:u32, from:u8, tag:u8, value:u8, kind:u8) -> u32 {
    let s = State{started:raw&1 != 0, p:opt(raw>>1), q:opt(raw>>3),
                  r:opt(raw>>5), decision:opt(raw>>7)};
    let (t,p) = match kind {
        0 => (State::fresh(),Plan::Idle),
        1 => on_timer(id,s,value),
        _ => on_frame(id,willing!=0,s,from,&[tag,value]),
    };
    let (action,frame) = match p {
        Plan::Idle => (0,[0,0]),
        Plan::Prepare => (1, prepare_frame()),
        Plan::Vote(v) => (2+v as u32,vote_frame(v)),
        Plan::Decide(v) => (4+v as u32,decision_frame(v)),
        Plan::Report(v) => (6+v as u32,[0,0]),
    };
    t.started as u32 | bits(t.p)<<1 | bits(t.q)<<3 | bits(t.r)<<5 |
        bits(t.decision)<<7 | action<<9 | (frame[0] as u32)<<12 | (frame[1] as u32)<<20
}
