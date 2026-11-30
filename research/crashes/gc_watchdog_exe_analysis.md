# Exe byte analysis without a disassembler, and the CL-131439 RVA map

Reference data from the GC-watchdog investigation ([gc_watchdog.md](gc_watchdog.md)).

## Exe analysis without a disassembler

- Exe analysis without a disassembler (method, VERIFIED 2026-11-25): resolve a stack value to a frame by checking the bytes before it (`E8 rel32` direct call → target; `FF 15 disp32` → IAT slot → import name); find a global by RIP-relative disp (target = next-instruction address + disp, so add the immediate size); find functions by UTF-16 string `lea` xrefs. Helpers: `src/tools/gc_stack_analyse.py` `PE` class (`.pdata` `func_of`).
- Tools (scratch, not in the repo yet): exact x64 `.pdata` unwinder over `stack_threads.bin` / `stack_samples.bin`; string-xref scanner (RIP-relative `lea`/`mov` to a UTF-16/ASCII string → containing function). Candidates for `gc_stack_analyse.py`.

## Exe RVA map (CL-131439)

- Exe RVA map (CL-131439, LOGGED 2026-11-25, no PDB, from callers/strings/stack position): `0x15B5330` IncrementalDestroyGarbage; `0x47AF1F0` LoadMap; `0x47B9120` TickWorldTravel; `0x479D120` Browse; `0x15B9D40` GC reachability; `0x1595AC0` GC clusters; `0x4605AF0` ready check (StaticMesh/Object `this`); `0x41AD070` MaterialInstance ready check; `0x32BF240` IsFenceComplete/CheckRenderingThreadHealth; `0x32B22C0` PumpMessages side; `0x1323130` event-wait helper; `0x149A6F0` yield/message wrapper; `0x12A5880` named-thread idle wait; `0x14A0B20` FEvent::Wait; `0x12A4520` named-thread idle stall; `0x12AB6C0` ProcessThreadUntilRequestReturn caller; `0x303C860` FVirtualTextureProducer::Release (was mislabelled RenderingThreadMain; byte decode 2026-11-25); `0x303CD20` FVirtualTextureProducerCollection::ReleaseProducer; `0x303CF70` FVirtualTextureSystem::ReleaseProducer; `0x467A240` FVirtualTexture2DResource::ReleaseRHI; `0x32A5B30` FRenderResource::ReleaseResource; `0x4674970` UTexture::ReleaseResource DeleteResource lambda; `0x3F54C60` GetRendererModule (lazy, LoadModuleChecked "Renderer" string at `0x9B746C8`); `0x1322CA0` thread Run; `0x32C7C40` StartRenderCommandFenceBundler; `0x32CB6D0` StopRenderCommandFenceBundler; `0x12AB090` TaskGraph named-thread ProcessTasks (strings "GraphTask", "Recursive waits are not allowed in single threaded mode."); `0x1626EB0` minidump writer.
