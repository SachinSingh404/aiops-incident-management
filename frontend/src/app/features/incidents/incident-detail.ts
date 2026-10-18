import { DatePipe } from '@angular/common';
import { Component, OnInit, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { ApiService } from '../../core/services/api.service';
import { Alert } from '../../core/models/alert';
import { IncidentEvidence } from '../../core/models/incident-evidence';
import { Incident, IncidentEvent, IncidentSeverity, IncidentStatus } from '../../core/models/incident';
import { Investigation } from '../../core/models/investigation';

@Component({
  selector: 'app-incident-detail',
  standalone: true,
  imports: [DatePipe, ReactiveFormsModule, RouterLink],
  templateUrl: './incident-detail.html',
  styleUrl: './incident-detail.scss',
})
export class IncidentDetail implements OnInit {
  private readonly api = inject(ApiService);
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  readonly incident = signal<Incident | null>(null);
  readonly events = signal<IncidentEvent[]>([]);
  readonly alerts = signal<Alert[]>([]);
  readonly evidence = signal<IncidentEvidence | null>(null);
  readonly investigations = signal<Investigation[]>([]);
  readonly loading = signal(true);
  readonly submittingNote = signal(false);
  readonly acknowledging = signal(false);
  readonly resolving = signal(false);
  readonly reopening = signal(false);
  readonly generatingReport = signal(false);
  readonly investigating = signal(false);
  readonly aiAnalysisId = signal<number | null>(null);
  readonly error = signal<string | null>(null);
  readonly statuses: IncidentStatus[] = ['open', 'investigating'];
  readonly severities: IncidentSeverity[] = ['low', 'medium', 'high', 'critical'];
  private incidentId = 0;

  readonly noteForm = new FormGroup({
    message: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.maxLength(10_000)] }),
    requestId: new FormControl('', { nonNullable: true, validators: [Validators.maxLength(128)] }),
    traceId: new FormControl('', { nonNullable: true, validators: [Validators.pattern(/^[0-9a-fA-F]{32}$/)] }),
  });
  readonly acknowledgementForm = new FormGroup({
    assignee: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.maxLength(100)] }),
  });
  readonly resolutionForm = new FormGroup({
    resolvedBy: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.maxLength(100)] }),
    resolutionNote: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.maxLength(10_000)] }),
  });
  readonly reopenForm = new FormGroup({
    reason: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.maxLength(10_000)] }),
  });

  ngOnInit(): void {
    this.incidentId = Number(this.route.snapshot.paramMap.get('id'));
    if (!Number.isSafeInteger(this.incidentId) || this.incidentId < 1) {
      this.loading.set(false);
      this.error.set('The requested incident identifier is invalid.');
      return;
    }
    this.load();
  }

  load(): void {
    this.loading.set(true);
    this.error.set(null);
    this.api.getIncident(this.incidentId).subscribe({
      next: (incident) => {
        this.incident.set(incident);
        if (!this.acknowledgementForm.controls.assignee.dirty) {
          this.acknowledgementForm.controls.assignee.setValue(incident.assignee ?? '');
        }
        if (!this.resolutionForm.controls.resolvedBy.dirty) {
          this.resolutionForm.controls.resolvedBy.setValue(incident.assignee ?? incident.resolved_by ?? '');
        }
        this.loading.set(false);
      },
      error: () => {
        this.error.set('Unable to load this incident. It may no longer exist.');
        this.loading.set(false);
      },
    });
    this.api.getIncidentEvents(this.incidentId).subscribe({
      next: (events) => this.events.set(events),
      error: () => this.events.set([]),
    });
    this.api.getAlerts(undefined, this.incidentId).subscribe({
      next: (alerts) => this.alerts.set(alerts),
      error: () => this.alerts.set([]),
    });
    this.api.getIncidentEvidence(this.incidentId).subscribe({
      next: (evidence) => this.evidence.set(evidence),
      error: () => this.evidence.set(null),
    });
    this.api.getInvestigations(this.incidentId).subscribe({
      next: (investigations) => this.investigations.set(investigations),
      error: () => this.investigations.set([]),
    });
  }

  addNote(): void {
    if (this.noteForm.invalid || this.submittingNote()) {
      this.noteForm.markAllAsTouched();
      return;
    }
    const value = this.noteForm.getRawValue();
    this.submittingNote.set(true);
    this.api
      .createIncidentEvent(this.incidentId, {
        message: value.message,
        request_id: value.requestId || null,
        trace_id: value.traceId || null,
      })
      .subscribe({
        next: () => {
          this.noteForm.reset({ message: '', requestId: '', traceId: '' });
          this.submittingNote.set(false);
          this.load();
        },
        error: () => {
          this.error.set('Unable to add the investigation note.');
          this.submittingNote.set(false);
        },
      });
  }

  updateStatus(status: IncidentStatus): void {
    this.updateIncident({ status });
  }

  updateSeverity(severity: IncidentSeverity): void {
    this.updateIncident({ severity });
  }

  acknowledge(): void {
    if (this.acknowledgementForm.invalid || this.acknowledging()) {
      this.acknowledgementForm.markAllAsTouched();
      return;
    }
    this.acknowledging.set(true);
    this.api.acknowledgeIncident(this.incidentId, this.acknowledgementForm.getRawValue()).subscribe({
      next: () => {
        this.acknowledgementForm.markAsPristine();
        this.acknowledging.set(false);
        this.load();
      },
      error: (response) => {
        this.error.set(response.status === 409 ? 'Resolved or closed incidents cannot be acknowledged.' : 'Unable to acknowledge this incident.');
        this.acknowledging.set(false);
      },
    });
  }

  resolve(): void {
    if (this.resolutionForm.invalid || this.resolving()) {
      this.resolutionForm.markAllAsTouched();
      return;
    }
    const value = this.resolutionForm.getRawValue();
    this.resolving.set(true);
    this.api.resolveIncident(this.incidentId, { resolved_by: value.resolvedBy, resolution_note: value.resolutionNote }).subscribe({
      next: () => {
        this.resolving.set(false);
        this.load();
      },
      error: () => {
        this.error.set('Unable to resolve this incident. Refresh and try again.');
        this.resolving.set(false);
      },
    });
  }

  reopen(): void {
    if (this.reopenForm.invalid || this.reopening()) {
      this.reopenForm.markAllAsTouched();
      return;
    }
    this.reopening.set(true);
    this.api.reopenIncident(this.incidentId, this.reopenForm.getRawValue()).subscribe({
      next: () => {
        this.reopenForm.reset({ reason: '' });
        this.reopening.set(false);
        this.load();
      },
      error: () => {
        this.error.set('Unable to reopen this incident. Refresh and try again.');
        this.reopening.set(false);
      },
    });
  }

  generateReport(): void {
    if (this.generatingReport()) return;
    this.generatingReport.set(true);
    this.error.set(null);
    this.api.generateIncidentReport(this.incidentId).subscribe({
      next: (report) => {
        this.generatingReport.set(false);
        void this.router.navigate(['/reports', report.id]);
      },
      error: () => {
        this.error.set('Unable to generate the incident report. Refresh and try again.');
        this.generatingReport.set(false);
      },
    });
  }

  runInvestigation(): void {
    if (this.investigating()) return;
    this.investigating.set(true);
    this.error.set(null);
    this.api.createInvestigation(this.incidentId).subscribe({
      next: () => {
        this.investigating.set(false);
        this.api.getInvestigations(this.incidentId).subscribe({ next: (items) => this.investigations.set(items) });
      },
      error: () => { this.error.set('Unable to run the local investigation. Refresh and try again.'); this.investigating.set(false); },
    });
  }

  runAiAnalysis(investigationId: number): void {
    if (this.aiAnalysisId() !== null) return;
    this.aiAnalysisId.set(investigationId);
    this.error.set(null);
    this.api.createAiAnalysis(this.incidentId, investigationId).subscribe({
      next: (updated) => {
        this.investigations.update((items) => items.map((item) => item.id === updated.id ? updated : item));
        this.aiAnalysisId.set(null);
      },
      error: (response) => {
        this.error.set(
          response.status === 503 ? 'OpenAI is not configured locally. Add OPENAI_API_KEY to .env and restart the backend.' :
          response.status === 429 ? 'OpenAI project quota or rate limit was reached. Check billing, usage limits, and model access before retrying.' :
          'AI analysis could not be completed.',
        );
        this.aiAnalysisId.set(null);
      },
    });
  }

  eventLabel(event: IncidentEvent): string {
    if (event.event_type === 'status_changed') return `Status: ${event.previous_value} → ${event.new_value}`;
    if (event.event_type === 'severity_changed') return `Severity: ${event.previous_value} → ${event.new_value}`;
    if (event.event_type === 'acknowledged') return 'Incident acknowledged';
    if (event.event_type === 'resolved') return 'Incident resolved';
    if (event.event_type === 'reopened') return 'Incident reopened';
    if (event.event_type === 'reopened_from_alert') return 'Incident reopened by alert';
    if (event.event_type === 'created') return 'Incident created';
    return 'Investigation note';
  }

  private updateIncident(update: { status?: IncidentStatus; severity?: IncidentSeverity }): void {
    this.api.updateIncident(this.incidentId, update).subscribe({
      next: () => this.load(),
      error: (response) => {
        this.error.set(response.status === 409 ? 'That status transition is not allowed.' : 'Unable to update the incident.');
      },
    });
  }
}
