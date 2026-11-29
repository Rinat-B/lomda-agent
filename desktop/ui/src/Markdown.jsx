import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

// Model and agent text as Markdown. Raw HTML is not rendered (react-markdown's default).
export default function Markdown({ text }) {
  return (
    <div className="md">
      <ReactMarkdown remarkPlugins={[remarkGfm]}>{text || ''}</ReactMarkdown>
    </div>
  );
}
