import argparse
from education import Education
p=argparse.ArgumentParser();p.add_argument('bank');p.add_argument('--approve-reviewed',action='store_true',help='Publish only after a teacher has reviewed the complete bank');a=p.parse_args();Education().import_bank(a.bank,a.approve_reviewed);print('Банк импортирован. Непроверенные вопросы остаются черновиками.')
