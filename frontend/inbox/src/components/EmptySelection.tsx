// EmptySelection — detail panel quand aucune conversation selectionnee
import React from "react";

export function EmptySelection(): React.ReactElement {
  return (
    <div className="conv-detail-empty">
      <p>Sélectionnez une conversation pour voir son détail.</p>
    </div>
  );
}
