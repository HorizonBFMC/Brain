import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { ApiService, DatalogRun } from '../../services/api.service';

@Component({
  selector: 'app-datalogs-settings',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './datalogs-settings.component.html',
  styleUrls: ['./datalogs-settings.component.css']
})
export class DatalogsSettingsComponent implements OnInit {
  runs: DatalogRun[] = [];
  loading = false;
  error = '';

  constructor(private api: ApiService) {}

  ngOnInit(): void {
    this.refresh();
  }

  refresh(): void {
    this.loading = true;
    this.error = '';
    this.api.getDatalogs().subscribe({
      next: res => {
        this.runs = res.runs ?? [];
        if (!res.success) { this.error = res.error ?? 'Nu am putut citi log-urile'; }
        this.loading = false;
      },
      error: () => {
        this.error = 'Backend-ul nu răspunde';
        this.loading = false;
      }
    });
  }

  download(run: DatalogRun): void {
    window.open(this.api.datalogDownloadUrl(run.name), '_blank');
  }

  // "20261210_200559" -> "10.12.2026 20:05:59"
  label(name: string): string {
    const m = name.match(/^(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})(\d{2})$/);
    return m ? `${m[3]}.${m[2]}.${m[1]} ${m[4]}:${m[5]}:${m[6]}` : name;
  }

  size(bytes: number): string {
    return bytes < 1024 ? `${bytes} B` : `${(bytes / 1024).toFixed(1)} KB`;
  }
}
