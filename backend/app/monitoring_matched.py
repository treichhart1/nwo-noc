"""Counterbalanced same-hardware component diagnosis, NEVER qualification."""
import argparse
import json

SCHEDULE=tuple(m for m in 'ABCDEFFEDCBA' for _ in range(10))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--layout',choices=('inline','process'),required=True);args=parser.parse_args()
    if args.layout=='inline':
        from app.monitoring_companion import Companion
        class MatchedInline(Companion):
            schedule=SCHEDULE
            def begin_round(self,number,at):
                self.set_mode(self.schedule[number-1]);super().begin_round(number,at)
        observer=MatchedInline(500)
    else:
        from app.monitoring_isolation import IsolatedCompanion
        observer=IsolatedCompanion(500,schedule=SCHEDULE)
    from app.monitoring_benchmark import measure
    result=measure(1000,sustained=True,diagnostic_rounds=120,mature_history=1000,combined_observer=observer)
    result['matched_layout']=args.layout
    result['matched_schedule']=list(SCHEDULE)
    print(json.dumps(result),flush=True)


if __name__=='__main__':main()
