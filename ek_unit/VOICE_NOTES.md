# Voice quality: what makes the calls feel unnatural

Measured from Bolna's logs of 9 real calls on 19 Dec 2026. The user's verdict: not natural or comfortable, repeats itself when it does not hear, weak speech detection.

## What the logs show
1. **Stray sounds count as answers.** Fragments such as "O.", "A.", "Hoi.", "7." and "To." are transcribed as if the person had replied, usually in the pause before the real answer. The agent then apologises and asks again, often over the person, who is just starting to speak. 11 of the 81 things it "heard" were fragments like this.
2. **It repeats whole questions word for word** after each fragment or interruption.
3. **"Okay." then about two seconds of silence, then the question.** We added "Okay." to replace Bolna's "Just give me a moment, I'll be back with you." It was heard 20 times in 9 calls (median silence after it 1.9 s).
4. **Slow turns.** About 0.5 s from final transcript to starting speech (p90 about 1.2 s), on top of our 900 ms wait for silence, plus a save on nearly every turn.
5. **"Hey, are you still there" at the wrong moment:** after goodbye, and right after the greeting.
6. **Hindi switch.** After "Haan haan batao" the call moved to Hindi, which was reasonable, but its Hindi replies were much weaker.
7. **Health questions get bundled,** so "no" is hard to interpret.

8. **It follows a script.** The prompt forced a save after almost every answer and silence while saving, so replies ignored what the person had just said.

## Why tuning did nothing before
In Bolna's public engine code, the Sarvam transcriber never uses `endpointing` or `vad_threshold` (the docs say they apply to every transcriber). Our 900 ms and 0.65 settings probably had no effect.

## Version 2, loaded 19 Dec 2026
- **Speech detection:** Sarvam replaced by Bolna's Syl, which their docs recommend for Indian phone audio. `vad_threshold` 0.6; waits for 450 to 600 ms of quiet, depending on the agent.
- **Interrupting:** two words now stop the agent (it needed three). Single stray words while it speaks are ignored.
- **Replies:** new prompt. React to what they said, answer their question first, accept several answers at once, vary wording, never repeat a sentence, wait when they say "wait".
- **"Okay." filler:** it plays only when the agent uses a tool without speaking, so the agent now reacts in its own words first. Fallback is "Got it."
- **Fewer saves** in the family call.
- **Model:** gpt-5.4-mini to gpt-5.6-terra with no extra reasoning. Could be slower; compare `llm` times with the old 0.24 to 0.43 s.
- **Noise cancellation:** level 80.

If soft "yes" or "haan" gets missed: `vad_threshold` to 0.5, then noise cancellation off. If it cuts people off: more `silence_duration_ms` (max 700). If replies are slow: back to gpt-5.4-mini.

### First real donor call on version 2 (141 s, mostly Hindi)
| | 9 earlier calls | This call |
|---|---|---|
| Stray sounds taken as answers | 11 of 81 | 0 of 14 |
| Model time to first word, typical | 0.24 to 0.43 s (one call) | 0.47 s, worst 1.1 s |
| Cost | 12 for a 94 s donor call | 25, of which the model is 13 |

All health questions were asked and answered. Found and fixed, not yet heard: assumed the donor was a woman in Hindi; "जी।" filler when a tool was used without speaking.
Still open: "one p m is better" in the middle of a Hindi call switched it to English; slower and dearer model.

## Comparison on the same donor call, 19 December
The user took both calls and preferred Soniox clearly.

| | Old chain (5 calls) | OpenAI Realtime | Soniox + ElevenLabs |
|---|---|---|---|
| Real pause before a reply, typical | 1.6 s | 2.4 s | 1.8 s |
| Worst silence | 3.1 s | 17.5 s, after the eligibility check | 2.6 s |
| Asked the donor's blood group | never | yes | yes |
| Hindi and English mixed | 2.5 to 3 s lost at each switch | written down as Korean, Turkish, Portuguese | heard well, no switching |
| Cost per minute | 13 | 14 | 12 |

Pauses are measured on the recordings, from the end of speech to the first sound. The log alone hides about a second.
Fixed after it, not yet heard on a call: "नहीं लिया है?" questions, where "no" could mean either; a 20 s booking speech; a reply in English during a Hindi call; "12:54 AM" as a deadline; a breath ("उह") taken as an answer.

## Known limits
- After its goodbye the agent stays on the line until the person speaks or 20 s pass. The engine has an `end_call` tool, but the public API drops the setting that turns it on. Worth asking the Bolna team at the event.
- Other transcribers to try: Deepgram Flux multilingual, Soniox.

## How to judge a change
Per call: stray fragments answered, repeated sentences, "Okay." fillers, seconds from the end of speech to the reply, and a 1-5 comfort score from the person on the phone.

Docs: https://www.bolna.ai/docs/api-reference/agent/v2/create and https://www.bolna.ai/docs/agent-setup/engine-tab.md
