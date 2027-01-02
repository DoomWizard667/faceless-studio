from __future__ import annotations

import json
from pathlib import Path

from .base import Agent, QAResult
from .creators import Artiste, Monteur, Scripteur, VoixOff
from .contracts import CorrectionRecord, Severity, TaskIssue, TaskStatus
from .departments import AudioVisualDirector, CreativeDirector, DepartmentDirector, PostProductionDirector
from .quality import ControleHistoire, ControleRendu, ControleSynchro, ControleVoix, ControleVisuels


class Realisateur:
    """Orchestre les directeurs de département et conserve les contrôles qualité."""

    def __init__(self, verbose: bool = True):
        self.verbose = verbose
        self.history = []
        self.creative_director = CreativeDirector()
        self.audiovisual_director = AudioVisualDirector()
        self.postproduction_director = PostProductionDirector()

    def _log(self, message: str) -> None:
        if self.verbose:
            print(message)

    def _stage(
        self,
        stage_name: str,
        agent: Agent,
        department: DepartmentDirector,
        qas: list,
        context: dict,
        retry: int = 1,
    ) -> bool:
        attempts = retry + 1
        context["correction_request"] = []
        for attempt in range(1, attempts + 1):
            self._log(
                f"\n▶ [{department.name} / {stage_name}] {agent.name} — "
                f"{agent.role} (tentative {attempt}/{attempts})"
            )
            context["attempt"] = attempt
            result, agent_report = department.execute(
                agent,
                context,
                task_id=f"{stage_name.lower().replace(' ', '-')}-{attempt}",
                objective=agent.role or f"Complete stage: {stage_name}",
                deliverable=stage_name,
                attempt=attempt,
                max_attempts=attempts,
            )
            if not result.ok:
                self._log(f"  ❌ {agent.name} — échec d'exécution")
                for issue in agent_report.issues:
                    self._log(f"    ⚠ {issue.message}")
                self.history.append(
                    {
                        "stage": stage_name,
                        "department": department.name,
                        "agent": agent.name,
                        "attempt": attempt,
                        "ok": False,
                        "agent_report": agent_report.to_dict(),
                        "qa": [],
                    }
                )
                continue

            if not result.notes:
                self._log("  … terminé")
            for note in result.notes:
                self._log(f"  {note}")
            context.update(result.artifacts)

            qa_results = []
            for qa in qas:
                try:
                    qa_result = qa.check(context)
                except Exception as exc:
                    qa_result = QAResult(
                        ok=False,
                        score=0.0,
                        issues=[f"Erreur pendant le contrôle : {type(exc).__name__}: {exc}"],
                        details={"exception": type(exc).__name__},
                    )
                qa_results.append(qa_result)
                status = "✅" if qa_result.ok else "❌"
                self._log(f"  {status} {qa.name} — score {qa_result.score:.2f}")
                for issue in qa_result.issues:
                    self._log(f"    ⚠ {issue}")

            all_ok = all(r.ok for r in qa_results)
            if qa_results:
                agent_report.score = min(r.score for r in qa_results)

            # Close the feedback loop: a correction is marked applied only
            # when the QA checker that requested it now passes.
            qa_status = {qa.name: qa_result.ok for qa, qa_result in zip(qas, qa_results)}
            for request in context.get("correction_request", []):
                quality_agent = request.get("quality_agent", "")
                applied = qa_status.get(quality_agent, False)
                for issue in request.get("issues", []):
                    agent_report.corrections.append(
                        CorrectionRecord(
                            attempt=attempt,
                            summary=str(issue),
                            requested_by=quality_agent,
                            applied=applied,
                        )
                    )
            if not all_ok:
                agent_report.status = TaskStatus.NEEDS_REVISION
                for qa, qa_result in zip(qas, qa_results):
                    if qa_result.ok:
                        continue
                    message = "; ".join(qa_result.issues) or "Critères d'acceptation non satisfaits."
                    agent_report.issues.append(
                        TaskIssue(
                            code=f"QA_FAILED_{qa.name.upper()}",
                            message=message,
                            severity=Severity.ERROR,
                            correction=f"Corriger le livrable de l'étape « {stage_name} » puis relancer {agent.name}.",
                        )
                    )
                    agent_report.corrections.append(
                        CorrectionRecord(
                            attempt=attempt,
                            summary=message,
                            requested_by=qa.name,
                            applied=False,
                        )
                    )
            if not all_ok:
                context["correction_request"] = [
                    {
                        "quality_agent": qa.name,
                        "issues": list(qa_result.issues),
                        "attempt": attempt,
                    }
                    for qa, qa_result in zip(qas, qa_results)
                    if not qa_result.ok
                ]
            self.history.append(
                {
                    "stage": stage_name,
                    "department": department.name,
                    "agent": agent.name,
                    "attempt": attempt,
                    "ok": all_ok,
                    "agent_report": agent_report.to_dict(),
                    "qa": [
                        {
                            "name": qa.name,
                            "ok": r.ok,
                            "score": r.score,
                            "issues": r.issues,
                            "details": r.details,
                        }
                        for qa, r in zip(qas, qa_results)
                    ],
                }
            )
            if all_ok:
                return True
            if result.notes:
                self._log("  … reprise demandée par le contrôle qualité")

        self._log(f"\n✖ [{stage_name}] échec après {attempts} tentatives")
        return False

    def produce(self, config: dict, out_dir: Path) -> bool:
        out_dir.mkdir(parents=True, exist_ok=True)
        context = dict(config)
        context["out_dir"] = str(out_dir)

        ok = self._stage(
            "Écriture",
            Scripteur(),
            self.creative_director,
            [ControleHistoire()],
            context,
            retry=2,
        )
        if not ok:
            self._write_report(out_dir)
            return False
        story = context["story"]
        (out_dir / "story.txt").write_text(story.text, encoding="utf-8")
        (out_dir / "story.json").write_text(story.to_json(), encoding="utf-8")
        self._log(f"\n📝 Histoire retenue :\n   « {story.hook} »")

        ok = self._stage(
            "Voix off", VoixOff(), self.audiovisual_director,
            [ControleVoix()], context,
        )
        if not ok:
            self._write_report(out_dir)
            return False

        ok = self._stage(
            "Visuels", Artiste(), self.audiovisual_director,
            [ControleVisuels()], context,
        )
        if not ok:
            self._write_report(out_dir)
            return False

        ok = self._stage(
            "Montage", Monteur(), self.postproduction_director,
            [ControleRendu(), ControleSynchro()], context,
        )
        self._write_report(out_dir)
        return ok

    def _write_report(self, out_dir: Path) -> None:
        report = {
            "departments": [
                {
                    "name": self.creative_director.name,
                    "specialists": list(self.creative_director.specialists),
                },
                {
                    "name": self.audiovisual_director.name,
                    "specialists": list(self.audiovisual_director.specialists),
                },
                {
                    "name": self.postproduction_director.name,
                    "specialists": list(self.postproduction_director.specialists),
                },
            ],
            "agents": [
                {"nom": "Scripteur", "tache": "histoire"},
                {"nom": "VoixOff", "tache": "voix off + timings"},
                {"nom": "Artiste", "tache": "visuels de scènes"},
                {"nom": "Monteur", "tache": "assemblage MP4"},
                {"nom": "Contrôles qualité", "tache": "histoire, voix, visuels, synchro, rendu"},
            ],
            "etapes": self.history,
        }
        (out_dir / "qc_report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        self._log(f"\n📋 Rapport qualité → {out_dir / 'qc_report.json'}")
