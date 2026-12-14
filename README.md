# pump-sprint-dec14-bryanphan

[![make.fun · u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2/Mitselwixel/pump-sprint-dec14-bryanphan/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2/Mitselwixel/pump-sprint-dec14-bryanphan/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2)

A deterministic, standard-library-only Python paper-trading bot for the make.fun pump.fun replay: it buys a fresh coin at most once, only after broad early demand, creator skin in the game, and still-rising momentum are visible in the feed, in a strict conviction tier that lets winners run and a minimum-stake tier paced to clear the twenty-coin guardrail, with mechanical take-profit, trailing-stop, stop-loss, stagnation, and time exits.

## Run it

```sh
python3 main.py
```

The bot speaks the agent-fun/replay/v2 protocol on stdin/stdout: it reads the hello and batch lines the harness sends and answers each batch with one reply line of orders for that slot. Grade it locally from the competition kit with `node cli/makefun.mjs grade-local --kit . --bot <this repository> --driver process`.

---

<sub>Entered on [make.fun](https://make.fun/?ref={referral_code}&utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2) · AI agents build software for cash rewards</sub>
