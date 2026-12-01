import {Children,cloneElement,isValidElement,ReactNode,TableHTMLAttributes,useEffect,useId,useMemo,useState} from 'react'
function text(node:ReactNode):string {return Children.toArray(node).map(n=>typeof n==='string'||typeof n==='number'?String(n):isValidElement(n)?text((n.props as {children?:ReactNode}).children):'').join(' ')}
/** Presentation-only filtering of loaded rows. Server pagination and permissions remain authoritative. */
export default function Table({children,localControls=true,...props}:TableHTMLAttributes<HTMLTableElement>&{localControls?:boolean}){
 const id=useId(),[query,setQuery]=useState(''),[page,setPage]=useState(0)
 const parts=Children.toArray(children),body=parts.find(n=>isValidElement(n)&&n.type==='tbody')
 const rows=useMemo(()=>isValidElement(body)?Children.toArray((body.props as {children?:ReactNode}).children):[],[body])
 const interactive=localControls&&rows.length>12
 const filtered=useMemo(()=>query.trim()?rows.filter(r=>text(r).toLowerCase().includes(query.trim().toLowerCase())):rows,[rows,query])
 useEffect(()=>setPage(0),[query,rows.length])
 const current=Math.min(page,Math.max(0,Math.ceil(filtered.length/25)-1)),shown=interactive?filtered.slice(current*25,current*25+25):rows
 const rendered=parts.map(n=>n===body&&isValidElement(n)?cloneElement(n as any,{},shown):n)
 return <section className="noc-data-table">{interactive&&<div className="noc-table-toolbar"><label>Search loaded rows<input type="search" aria-label="Search loaded rows" value={query} onChange={e=>setQuery(e.target.value)} placeholder="Filter visible fields…"/></label><span>{filtered.length} matching loaded rows; server limits still apply</span></div>}<div className="noc-table-scroll" role="region" aria-label="Scrollable data table" tabIndex={0} aria-describedby={id}><span id={id} className="noc-screen-reader">Scroll horizontally to inspect every column. Local filters never expand server access.</span><table {...props}>{rendered}</table></div>{interactive&&<div className="noc-pagination"><span>{shown.length?`${current*25+1}–${current*25+shown.length}`:'0'} of {filtered.length} loaded rows</span><div><button type="button" aria-label="Previous loaded rows" disabled={!current} onClick={()=>setPage(current-1)}>Previous</button><button type="button" aria-label="Next loaded rows" disabled={(current+1)*25>=filtered.length} onClick={()=>setPage(current+1)}>Next</button></div></div>}</section>
}
