import { DatePipe } from '@angular/common';
import { Component, OnInit, inject, signal } from '@angular/core';
import { FormControl, ReactiveFormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { IncidentReportPage } from '../../core/models/report';
import { ApiService } from '../../core/services/api.service';

@Component({
  selector: 'app-reports',
  standalone: true,
  imports: [DatePipe, ReactiveFormsModule, RouterLink],
  templateUrl: './reports.html',
  styleUrl: './reports.scss',
})
export class Reports implements OnInit {
  private readonly api = inject(ApiService);
  private readonly router = inject(Router);
  readonly reports = signal<IncidentReportPage | null>(null);
  readonly loading = signal(true);
  readonly generating = signal(false);
  readonly error = signal<string | null>(null);
  readonly incidentId = new FormControl('', { nonNullable: true });
  readonly page = signal(1);
  readonly pageSize = 20;

  ngOnInit(): void { this.load(); }

  load(page = this.page()): void {
    this.loading.set(true);
    this.error.set(null);
    this.page.set(page);
    const incidentId = this.readIncidentId();
    if (this.incidentId.value.trim() && incidentId === null) {
      this.loading.set(false);
      this.error.set('Enter a positive incident ID to filter reports.');
      return;
    }
    this.api.getReportPage({ page, pageSize: this.pageSize, incidentId: incidentId ?? undefined }).subscribe({
      next: (reports) => { this.reports.set(reports); this.loading.set(false); },
      error: () => { this.error.set('Unable to load reports. Refresh and try again.'); this.loading.set(false); },
    });
  }

  generate(): void {
    const incidentId = this.readIncidentId();
    if (incidentId === null || this.generating()) {
      this.error.set('Enter the positive incident ID to generate its report.');
      return;
    }
    this.generating.set(true);
    this.error.set(null);
    this.api.generateIncidentReport(incidentId).subscribe({
      next: (report) => { this.generating.set(false); void this.router.navigate(['/reports', report.id]); },
      error: (response) => {
        this.error.set(response.status === 404 ? 'That incident does not exist.' : 'Unable to generate the report.');
        this.generating.set(false);
      },
    });
  }

  clearFilter(): void { this.incidentId.setValue(''); this.load(1); }
  previousPage(): void { if (this.page() > 1) this.load(this.page() - 1); }
  nextPage(): void {
    const reports = this.reports();
    if (reports && this.page() * this.pageSize < reports.total) this.load(this.page() + 1);
  }
  totalPages(): number { const reports = this.reports(); return reports ? Math.max(1, Math.ceil(reports.total / this.pageSize)) : 1; }

  private readIncidentId(): number | null {
    const value = this.incidentId.value.trim();
    if (!value || !/^\d+$/.test(value)) return null;
    const id = Number(value);
    return Number.isSafeInteger(id) && id > 0 ? id : null;
  }
}
