import { DatePipe } from '@angular/common';
import { Component, OnInit, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { ApiService } from '../../core/services/api.service';
import { IncidentCreate, IncidentPage, IncidentSeverity, IncidentStatus } from '../../core/models/incident';

@Component({
  selector: 'app-incidents',
  standalone: true,
  imports: [DatePipe, ReactiveFormsModule, RouterLink],
  templateUrl: './incidents.html',
  styleUrl: './incidents.scss',
})
export class Incidents implements OnInit {
  private readonly api = inject(ApiService);
  readonly incidents = signal<IncidentPage>({ items: [], total: 0, page: 1, page_size: 20 });
  readonly loading = signal(true);
  readonly submitting = signal(false);
  readonly error = signal<string | null>(null);
  readonly statuses: IncidentStatus[] = ['open', 'investigating', 'resolved', 'closed'];
  readonly severities: IncidentSeverity[] = ['low', 'medium', 'high', 'critical'];

  readonly filters = new FormGroup({
    status: new FormControl<IncidentStatus | ''>('', { nonNullable: true }),
    severity: new FormControl<IncidentSeverity | ''>('', { nonNullable: true }),
    source: new FormControl('', { nonNullable: true }),
    assignee: new FormControl('', { nonNullable: true }),
    acknowledged: new FormControl<'all' | 'true' | 'false'>('all', { nonNullable: true }),
    search: new FormControl('', { nonNullable: true }),
    sort: new FormControl<'created_at' | 'updated_at'>('updated_at', { nonNullable: true }),
    direction: new FormControl<'asc' | 'desc'>('desc', { nonNullable: true }),
  });

  readonly createForm = new FormGroup({
    title: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.maxLength(255)] }),
    description: new FormControl('', { nonNullable: true, validators: [Validators.maxLength(10_000)] }),
    source: new FormControl('manual', { nonNullable: true, validators: [Validators.required, Validators.maxLength(100)] }),
    severity: new FormControl<IncidentSeverity>('medium', { nonNullable: true }),
  });

  ngOnInit(): void {
    this.loadIncidents();
  }

  loadIncidents(): void {
    this.loading.set(true);
    this.error.set(null);
    const { status, severity, source, assignee, acknowledged, search, sort, direction } = this.filters.getRawValue();
    this.api.getIncidentPage({
      page: this.incidents().page,
      pageSize: this.incidents().page_size,
      status: status || undefined,
      severity: severity || undefined,
      source: source.trim() || undefined,
      assignee: assignee.trim() || undefined,
      acknowledged: acknowledged === 'all' ? undefined : acknowledged === 'true',
      search: search.trim() || undefined,
      sort,
      direction,
    }).subscribe({
      next: (incidents) => {
        this.incidents.set(incidents);
        this.loading.set(false);
      },
      error: () => {
        this.error.set('Unable to load incidents. Confirm that the backend is running, then try again.');
        this.loading.set(false);
      },
    });
  }

  clearFilters(): void {
    this.filters.reset({ status: '', severity: '', source: '', assignee: '', acknowledged: 'all', search: '', sort: 'updated_at', direction: 'desc' });
    this.incidents.set(this.emptyPage());
    this.loadIncidents();
  }

  applyFilters(): void {
    this.incidents.set({ ...this.incidents(), page: 1 });
    this.loadIncidents();
  }

  changePage(page: number): void {
    if (page < 1 || page > this.pageCount()) return;
    this.incidents.set({ ...this.incidents(), page });
    this.loadIncidents();
  }

  pageCount(): number {
    return Math.max(1, Math.ceil(this.incidents().total / this.incidents().page_size));
  }

  createIncident(): void {
    if (this.createForm.invalid || this.submitting()) {
      this.createForm.markAllAsTouched();
      return;
    }
    this.submitting.set(true);
    this.error.set(null);
    const value = this.createForm.getRawValue();
    const payload: IncidentCreate = {
      title: value.title,
      description: value.description || null,
      source: value.source,
      severity: value.severity,
    };
    this.api.createIncident(payload).subscribe({
      next: () => {
        this.createForm.reset({ title: '', description: '', source: 'manual', severity: 'medium' });
        this.submitting.set(false);
        this.loadIncidents();
      },
      error: () => {
        this.error.set('Unable to create the incident. Review the form and try again.');
        this.submitting.set(false);
      },
    });
  }

  private emptyPage() {
    return { items: [], total: 0, page: 1, page_size: 20 };
  }
}
