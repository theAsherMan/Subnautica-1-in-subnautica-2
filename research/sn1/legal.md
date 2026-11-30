# SN1 legal position

Position paper (web check 2026-11-19), kept in full in pass 2 (2026-11-28); section keeps its old number 9 because other notes cite it.

## 9. Legal position on shipping SN1-derived data (web check 2026-11-19; not legal advice)
**Update 2026-11-30 (user's reading):** the user read the Fan Content Creation Guidelines (`subnautica.com/en/policy/content-guidelines`) in a browser. They are very permissive for non-monetised, respectful work; permission is required for selling, among other cases the user judged not relevant. No individual permission was granted to this project. The page text is not saved here and no agent has read it. This supersedes the NOT CHECKED note on §6(a) and the 2026-11-19 conclusion below, which was reached without that page and is kept as background. Current state: `research/status.md` "Distribution target".

Question: may the mod download contain pre-built assets made from SN1 data (terrain meshes, object placements, models)? This is "option 3".
The alternatives are: each user cooks locally (option 1), or the mod loads converted files at runtime (option 2).

**Primary source read: SN2 Terms of Service** (Steam EULA `1962700_eula_0`, effective 2026-05-21). Relevant clauses:
- §1: licence "solely for personal use". The only explicit creative permission is gameplay videos and screenshots.
- §3(e): no copies of the Game.
- §3(f): no distributing or uploading without prior written consent; no downloading content from the Game with any tool.
- §3(g): no "reverse engineer, derive source code, modify, decompile, disassemble, or create derivative works of the Game". Lawful modifications are "deemed assigned to … the Company".
- §3(l): no data that "mimic[s] the data or functionality in the Game".
- §5: "you may not create works based on the Game IP or modify, distribute, or transmit the Game IP".
- §6(a): fan content must follow the Fan Content Creation Guidelines (`subnautica.com/en/policy/content-guidelines`). That page renders client-side; its text was not readable and is NOT CHECKED.

**Informal statements, all secondary sources:**
- UWE community staff said they "will not be taking action against player made mods, as long as they follow the few simple rules … (like not selling the mods)".
- Official FAQ (`subnautica.com/en/policy_faq`): modding is not officially supported in Early Access, and making mods gives no ownership of the IP.
- A KRAFTON "June 2026 clarification", reported only by a third-party guide and not found at the source: donations are fine, no paywalls, no multiplayer or anti-cheat tampering.
- A ToS revision was promised after the May 2026 backlash. Later Steam EULA versions could not be loaded. Re-check before release.

**SN1's own terms:** not found. The Steam EULA page `264710_eula_0` fails to load, and nothing turned up on unknownworlds.com. Default copyright applies: SN1 terrain, placements and models are Unknown Worlds' copyrighted content.

**Conclusion:**
- Nothing published grants a right to redistribute SN1 content. The SN2 ToS forbids distributing or modifying game IP without written consent, and the tolerance statement covers mods in general, not shipping another game's assets.
- The whole SN2 modding scene, our UE4SS and modkit work included, already runs on informal tolerance rather than permission.
- Option 3 crosses a clearer line: it republishes a whole copyrighted map, and a convenient download could stand in for owning SN1.
- Options 1 and 2 ship no UWE content, only our code. The user extracts from their own copy.
- **Option 3 is viable only with written permission from Unknown Worlds / KRAFTON.** Ask through official support or community channels, and present it as non-commercial, free, and requiring ownership of SN1.
