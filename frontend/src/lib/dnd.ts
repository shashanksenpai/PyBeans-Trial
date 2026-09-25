/** Shared between Toolbox.tsx (drag source) and Canvas.tsx (drop target). */
export const WIDGET_DRAG_MIME_TYPE = 'application/x-pybeans-widget-type'

/** Phase 11: ObjectHierarchy's own drag-to-reparent (drag source AND
 * drop target are both rows in the same tree). A distinct type from
 * WIDGET_DRAG_MIME_TYPE -- that one carries a widget_type id (create a
 * new widget); this one carries an existing node_id (move a widget) --
 * reusing the same type would risk Canvas.tsx's handleDrop
 * misinterpreting a stray hierarchy-row drag as "create a new widget
 * of type <node_id>" if it ever landed over the canvas. */
export const HIERARCHY_NODE_DRAG_MIME_TYPE = 'application/x-pybeans-node-id'
