"""Reserve one editor start for each upstream k=1 stage."""

STAGES = ("INV", "DOM", "Compose", "Reflect")
LABELS = dict(zip(("inv1.a1", "dom1.a1", "agg1.a1", "experience.agg1"), STAGES))


def stage_for(label):
    return LABELS.get(label)


def proposer_class():
    from harness2.core.proposer import ProposerError
    from hermit.agent.evolver.methods.harness2_upstream.channel import FrameworkProposer

    class ReservedProposer(FrameworkProposer):
        def call(self, mission, context_dir, label, **options):
            stage = stage_for(label)
            started = self.__dict__.setdefault("_aethel_stage_starts", set())
            with self._usage_lock:
                if stage is None or stage in started:
                    raise ProposerError("This stage has no retry allocation under the approved editor cap")
                started.add(stage)
            options["max_attempts"] = 1
            return super().call(mission, context_dir, label, **options)

    return ReservedProposer


# The pinned Hermit integration loads this entry point only inside its native runtime.
ReservedProposer = proposer_class()

