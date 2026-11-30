import {TableHTMLAttributes,useId} from 'react'

/** Preserve native table semantics and every record; scroll inside the table, never the document. */
export default function Table({children,...props}:TableHTMLAttributes<HTMLTableElement>){
 const id=useId()
 return <div className="noc-table-scroll" role="region" aria-label="Scrollable data table" tabIndex={0} aria-describedby={id}><span id={id} className="noc-screen-reader">Scroll horizontally to inspect all columns. Existing record filters and pagination remain available.</span><table {...props}>{children}</table></div>
}
