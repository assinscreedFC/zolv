// InboxLayout — deux colonnes: 280px liste | detail panel
import React from "react";

interface InboxLayoutProps {
  listPanel: React.ReactNode;
  detailPanel: React.ReactNode;
}

export function InboxLayout({
  listPanel,
  detailPanel,
}: InboxLayoutProps): React.ReactElement {
  return (
    <div className="inbox-layout">
      <aside className="inbox-list-panel">
        <div className="inbox-list-header">
          <h1>Boîte de réception</h1>
        </div>
        <div className="inbox-list-scroll">{listPanel}</div>
      </aside>
      <main className="inbox-detail-panel">{detailPanel}</main>
    </div>
  );
}
