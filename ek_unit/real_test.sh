#!/bin/zsh
# Real phone test on one phone. Only use a number whose owner agreed. Needs the ngrok tunnel to be up.
# Usage: ./real_test.sh full|donor +91XXXXXXXXXX [max calls]
#        ./real_test.sh team FAMILY_PHONE CENTRE_PHONE DONOR_PHONE [max calls]
#   team:  three people, three phones, up to two calls at once.
#   full:  you play the family, blood centre A and the donor Meera. Say the blood group is O positive, or Meera is never called.
#   donor: the family and centres are scripted; only Meera rings you.
cd ${0:a:h}; export NO_PROXY='*' no_proxy='*'; MODE=$1; PHONE=$2; LIMIT=${3:-2}; CENTRE=$2; DONOR=$2; AT_ONCE=1
[[ $MODE == team ]] && { CENTRE=$3; DONOR=$4; LIMIT=${5:-7}; AT_ONCE=2; }
[[ $MODE == full || $MODE == donor || $MODE == team ]] || { echo "Usage: ./real_test.sh full|donor +91XXXXXXXXXX [max calls]"; exit 1; }
for n in $PHONE $CENTRE $DONOR; do [[ $n =~ '^\+91[6-9][0-9]{9}$' ]] || { echo "Give each phone as +91 and ten digits"; exit 1; }; done; [[ -n $CENTRE && -n $DONOR ]] || { echo "team needs three phones"; exit 1; }
[ -f data/server.pid ] && kill $(cat data/server.pid) 2>/dev/null; while kill -0 $(cat data/server.pid) 2>/dev/null; do sleep 0.1; done
if [ -f data/ek.db ]; then D=data/old/$(date +%m%d-%H%M%S); mkdir -p $D; mv data/ek.db* $D/; fi
U=$(grep -oE 'https://[^"]+ngrok[^"]+' data/ngrok.log | head -1)
nohup .venv/bin/python -u server.py --public-url "$U" --allow-calls --call-limit $LIMIT --max-calls $AT_ONCE > data/server.log 2>&1 & P=$!; echo $P > data/server.pid
stop() { echo "$1"; kill $P; exit 1; }
until curl -sf localhost:8787/api/state >/dev/null; do kill -0 $P 2>/dev/null || { cat data/server.log; exit 1; }; sleep 0.3; done
S=$(python3 -c "import json;print(json.load(open('data/secrets.json'))['tools'])"); J='content-type: application/json'
[ "$(curl -s -o /dev/null -w '%{http_code}' -H "X-Ek-Secret: $S" -H "$J" -X POST -d '{"call_ref":"x"}' "$U/hook/check_eligibility")" = 200 ] || stop "Bolna cannot reach the tools: is the tunnel up?"
Q() { sqlite3 -cmd '.timeout 4000' data/ek.db "$1"; }
person() { curl -sf -X POST localhost:8787/api/people/$(Q "select id from people where name='$1'") -H "$J" -d "{\"name\":\"$2\",\"line\":\"phone\",\"phone\":\"$3\",\"consent\":true}" >/dev/null || stop "could not set $2"; }
person "Meera (demo)" Meera $DONOR
if [ $MODE != donor ]; then
  person "Demo Centre A" "Demo Centre A" $CENTRE
  curl -sf -X POST localhost:8787/api/cases -H "$J" -d "{\"name\":\"Family\",\"mode\":\"phone\",\"phone\":\"$PHONE\"}" >/dev/null || stop "could not open the case"
else
  curl -sf -X POST localhost:8787/api/cases -H "$J" -d '{"name":"Family","mode":"sim"}' >/dev/null || stop "could not open the case"
  # A simulated case never dials real phones, so switch it over once the scripted family has confirmed.
  for i in $(seq 300); do Q "update cases set mode='phone' where id=1 and confirmed=1"; [ "$(Q "select mode from cases where id=1")" = phone ] && break; sleep 0.1; done
fi
for i in $(seq 120); do [ "$(Q "select count(*) from calls where line='phone' and execution_id is not null")" -ge 1 ] && break; sleep 0.5; done
Q "select id,role,line,person_name,status,outcome,summary from calls"; cat data/server.log
[ "$(Q "select count(*) from calls where line='phone' and execution_id is not null")" -ge 1 ] || stop "No real call was placed"
