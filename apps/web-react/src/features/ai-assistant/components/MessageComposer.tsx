import { useState, useRef, useEffect } from 'react';
import { Input } from 'antd';

interface MessageComposerProps {
  onSend: (content: string) => void;
  isSending?: boolean;
  disabled?: boolean;
  disabledReason?: string;
  autoFocus?: boolean;
  placeholder?: string;
}

const DEFAULT_PLACEHOLDER =
  '描述你想分析的需求，例如：我们需要优化退款审批流程……';

const HINT_STYLE: React.CSSProperties = {
  fontSize: 11,
  color: 'var(--rp-secondary)',
  textAlign: 'right',
  marginTop: 4,
  userSelect: 'none',
};

export function MessageComposer({
  onSend,
  isSending = false,
  disabled = false,
  disabledReason,
  autoFocus = false,
  placeholder = DEFAULT_PLACEHOLDER,
}: MessageComposerProps) {
  const [value, setValue] = useState('');
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const composingRef = useRef(false);

  useEffect(() => {
    if (autoFocus && inputRef.current) {
      const timer = setTimeout(() => inputRef.current?.focus(), 100);
      return () => clearTimeout(timer);
    }
  }, [autoFocus]);

  const handleSend = () => {
    if (composingRef.current) return;
    const trimmed = value.trim();
    if (!trimmed || isSending || disabled) return;
    onSend(trimmed);
    setValue('');
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey && !composingRef.current) {
      e.preventDefault();
      handleSend();
    }
  };

  return (
    <div>
      <Input.TextArea
        ref={inputRef}
        value={value}
        onChange={(e) => setValue(e.target.value)}
        onKeyDown={handleKeyDown}
        onCompositionStart={() => {
          composingRef.current = true;
        }}
        onCompositionEnd={() => {
          composingRef.current = false;
        }}
        placeholder={placeholder}
        autoSize={{ minRows: 3, maxRows: 8 }}
        disabled={disabled || isSending}
        aria-label="输入需求分析内容"
      />
      <div style={HINT_STYLE}>
        {disabled && disabledReason
          ? disabledReason
          : 'Enter 发送 · Shift+Enter 换行'}
      </div>
    </div>
  );
}
