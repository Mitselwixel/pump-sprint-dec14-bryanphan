# Build log

Fresh entry for the Pump.fun 6H Paper Sprint (Dec 14) bounty, built from the
competition kit downloaded after the bounty opened (kit tarball sha256
matched the `x-kit-tarball-sha256` response header). All tuning below is on
the kit's dev window with `grade-local --driver process --worktree`; each run
executed the bot twice and reproduced byte for byte. The dev window spans
about 24 hours of sampled flow while the final is 6 hours, so trade counts
were read as a rate: the guardrail needs 20 round-tripped coins in the
final, roughly 80 at the dev window's rate.

## Iterations (dev net PnL, coins traded)

1. Single selective tier (real quote at least 3 SOL, 12+ buyers, price
   1.8-6x launch, 0.04 SOL stake, take-profit 1.45, stop 0.72):
   -0.307 SOL over 53 coins. Too much churn for the fee load.
2. Earlier and looser entries (1.25-3x, 8+ buyers, quicker exits):
   -0.324 SOL over 67 coins, win rate 22%. Buying earlier was worse, not
   better; the extra trades were mostly fee donations.
3. Much stricter (5 SOL real, 20+ buyers, 2-5x, creator buy at least
   0.1 SOL, winners allowed to run to a 1.8 take-profit behind a trailing
   stop): -0.113 SOL over 21 coins. Selectivity clearly helped, but 21
   coins in a 24-hour dev window would miss the 20-coin guardrail in a
   6-hour final.
4. Slightly relaxed strict tier (4 SOL real, 16+ buyers, 1.8-5.5x):
   -0.090 SOL over 22 coins. Tightening the stop to 0.85 and the
   stagnation exit barely moved it (-0.092).
5. Same entries, exits that let winners run (take-profit 3.0, trailing
   stop arms at 1.8 and exits at 70% of peak, 3000-slot maximum hold):
   +0.033 SOL over 22 coins, but the top 3 coins were 97% of gains. The
   strict tier has a real right tail; it just cannot supply enough coins.
6. Two tiers: the strict tier above at 0.05 SOL, plus a looser
   minimum-stake tier that only trades while the entry count is behind
   the pace needed for 20+ round trips in six hours, with a new filter
   requiring the price to still be within 15% of its post-launch peak.
   First cut: -0.104 SOL over 76 coins.
7. Tier-B exits matter more than tier-B entries. Letting tier-B winners
   run (take-profit 2.2) gave -0.218 SOL; quick mechanical exits
   (take-profit 1.35, trailing arm 1.2, stop 0.80, stagnation 300 slots)
   gave -0.037 SOL over the same 76 coins. Tier A kept its wide exits:
   narrowing them cost about 0.10 SOL.
8. Tier-B stake cut from 0.02 to 0.012 SOL (still above the 0.01 SOL
   round-trip guardrail): -0.004, then +0.016 SOL. Marginal coins should
   be bought at marginal size; the conviction tier carries the PnL.
9. Tier B loosened a little for guardrail supply (9+ buyers, 1.8 SOL
   real, 1.3-4.5x) and the pace target raised: +0.013 SOL over 83 coins,
   win rate 29%, max drawdown 1.2%, guardrails met. This is the shipped
   configuration: a roughly break-even-to-positive dev profile with
   enough trade rate for the final guardrail, rather than the fragile
   strict-only maximum.

## Honest caveats

Dev profit is concentrated: the top 3 coins are about 83% of gains and
without them the dev window loses about 0.29 SOL. The 90% interval crosses
zero. The kit stress test agrees: over 20 block-surrogate rebuilds of the
dev window the median was -0.16 SOL (p10 -0.26, p90 -0.06), 18 of 20 lost
money, and the dev score sat above 18 of 20 copies. This is a selective
momentum bot with a fat right tail and a small bleed elsewhere, not a
proven edge; the final window decides.
