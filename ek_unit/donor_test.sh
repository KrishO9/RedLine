#!/bin/zsh
# Real donor test: the family and centres are scripted, only "Meera" rings a real phone.
# Usage: ./donor_test.sh +91XXXXXXXXXX [max calls]   Only use a number whose owner agreed. Needs the ngrok tunnel to be up.
cd ${0:a:h}; export NO_PROXY='*' no_proxy='*'; PHONE=$1; LIMIT=${2:-2}
[[ $PHONE =~ '^\+91[6-9][0-9]{9}$' ]] || { echo "Give the phone as +91 and ten digits"; exit 1; }
[ -f data/server.pid ] && kill $(cat data/server.pid) 2>/dev/null; while kill -0 $(cat data/server.pid) 2>/dev/null; do sleep 0.1; done
if [ -f data/ek.db ]; then D=data/old/$(date +%m%d-%H%M%S); mkdir -p $D; mv data/ek.db* $D/; fi
U=$(grep -oE 'https://[^"]+ngrok[^"]+' data/ngrok.log | head -1)
nohup .venv/bin/python -u server.py --public-url "$U" --allow-calls --call-limit $LIMIT --max-calls 1 > data/server.log 2>&1 & P=$!; echo $P > data/server.pid
stop() { echo "$1"; kill $P; exit 1; }
until curl -sf localhost:8787/api/state >/dev/null; do kill -0 $P 2>/dev/null || { cat data/server.log; exit 1; }; sleep 0.3; done
S=$(python3 -c "import json;print(json.load(open('data/secrets.json'))['tools'])"); J='content-type: application/json'
[ "$(curl -s -o /dev/null -w '%{http_code}' -H "X-Ek-Secret: $S" -H "$J" -X POST -d '{"call_ref":"x"}' "$U/hook/save_donor_body")" = 200 ] || stop "Bolna cannot reach the tools: is the tunnel up?"
Q() { sqlite3 -cmd '.timeout 4000' data/ek.db "$1"; }
ID=$(Q "select id from people where name='Meera (demo)'")
curl -sf -X POST localhost:8787/api/people/$ID -H "$J" -d "{\"name\":\"Meera\",\"line\":\"phone\",\"phone\":\"$PHONE\",\"consent\":true}" >/dev/null || stop "could not set Meera"
curl -sf -X POST localhost:8787/api/cases -H "$J" -d '{"name":"Family","mode":"sim"}' >/dev/null || stop "could not open the case"
# A simulated case never dials real phones, so switch it over once the scripted family has confirmed.
for i in $(seq 300); do Q "update cases set mode='phone' where id=1 and confirmed=1"; [ "$(Q "select mode from cases where id=1")" = phone ] && break; sleep 0.1; done
for i in $(seq 120); do [ "$(Q "select count(*) from calls where line='phone' and execution_id is not null")" -ge 1 ] && break; sleep 0.5; done
Q "select id,role,line,person_name,status,outcome,summary from calls"; cat data/server.log
[ "$(Q "select count(*) from calls where line='phone' and execution_id is not null")" -ge 1 ] || stop "No real call was placed"
