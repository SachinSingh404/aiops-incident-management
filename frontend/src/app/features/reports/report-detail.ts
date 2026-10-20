import { DatePipe } from '@angular/common';
import { Component, OnInit, inject, signal } from '@angular/core';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { IncidentReportDetail } from '../../core/models/report';
import { ApiService } from '../../core/services/api.service';

@Component({
  selector: 'app-report-detail',
  standalone: true,
  imports: [DatePipe, RouterLink],
  templateUrl: './report-detail.html',
  styleUrl: './report-detail.scss',
})
export class ReportDetail implements OnInit {
  private readonly api = inject(ApiService);
  private readonly route = inject(ActivatedRoute);
  readonly report = signal<IncidentReportDetail | null>(null);
  readonly loading = signal(true);
  readonly error = signal<string | null>(null);

  ngOnInit(): void {
    const id = Number(this.route.snapshot.paramMap.get('id'));
    if (!Number.isSafeInteger(id) || id < 1) {
      this.loading.set(false);
      this.error.set('The requested report identifier is invalid.');
      return;
    }
    this.api.getReport(id).subscribe({
      next: (report) => { this.report.set(report); this.loading.set(false); },
      error: () => { this.error.set('Unable to load this report. It may no longer exist.'); this.loading.set(false); },
    });
  }

  exportUrl(format: 'markdown' | 'json'): string | null {
    const report = this.report();
    return report ? this.api.getReportExportUrl(report.id, format) : null;
  }
}
