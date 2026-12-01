import React from "react";
import { Card } from "@/components/ui/card";
import { StatusBadge } from "@/components/ui/badge";
import { DataTableContainer, DataTableHeaderRow, EmptyState } from "@/components/ui/data-table";
import { PageHeader } from "@/components/ui/page-header";

export interface DomainScaffoldProps {
  title: string;
  subtitle: string;
  phaseBadge: string;
  columns: { label: string; align?: "left" | "right" }[];
  emptyIcon: React.ComponentType<{ className?: string }>;
  emptyTitle: string;
  emptyDescription: string;
}

export function DomainTableScaffold({
  title,
  subtitle,
  phaseBadge,
  columns,
  emptyIcon,
  emptyTitle,
  emptyDescription,
}: DomainScaffoldProps) {
  return (
    <div>
      <PageHeader
        title={title}
        subtitle={subtitle}
        actions={<StatusBadge tone="info">{phaseBadge}</StatusBadge>}
      />

      <Card>
        <DataTableContainer>
          <thead>
            <DataTableHeaderRow>
              {columns.map((col) => (
                <th
                  key={col.label}
                  className={
                    col.align === "right" ? "px-5 py-3 text-right" : "px-5 py-3 text-left"
                  }
                >
                  {col.label}
                </th>
              ))}
            </DataTableHeaderRow>
          </thead>
          <tbody>
            <tr>
              <td colSpan={columns.length}>
                <EmptyState
                  icon={emptyIcon}
                  title={emptyTitle}
                  description={emptyDescription}
                />
              </td>
            </tr>
          </tbody>
        </DataTableContainer>
      </Card>
    </div>
  );
}
