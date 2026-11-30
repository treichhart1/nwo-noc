export default function WorkflowGuide({labels,selected=0,label='Review workflow'}:{labels:string[];selected?:number;label?:string}){
 return <nav className="noc-workflow-nav" aria-label={label}><ol className="noc-workflow-steps">{labels.map((text,i)=><li key={text} aria-current={i===selected?'step':undefined}><b>{i+1}</b><span>{text}</span></li>)}</ol></nav>
}
