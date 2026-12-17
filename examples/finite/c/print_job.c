#include <stdbool.h>

typedef enum { Draft, Queued, Done } State;
typedef enum { Submit, Print, Pause } Action;

bool advance(State s, Action a, State *out) {
    if (s == Draft && a == Submit) *out = Queued;
    else if (s == Queued && a == Print) *out = Done;
    else if (s == Queued && a == Pause) *out = s;
    else return false;
    return true;
}
