import { useState, useRef, useEffect } from 'react';
import { Button, Input, Tooltip } from 'antd';
import { SendOutlined, PauseCircleOutlined } from '@ant-design/icons';

interface MessageComposerProps {
  onSend: (content: string) => void;
  onCancel?: () => void;
  isSending?: boolean;
  disabled?: boolean;
  disabledReason?: string;
  autoFocus?: boolean;
  placeholder?: string;
}

const DEFAULT_PLACEHOLDER =
  '描述你想分析的需求，例如：我们需要优化退款审批流程……';

export function MessageComposer({
  onSend,
  onCancel,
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

  const input = (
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
  );

  return (
    <div style={{ display: 'flex', gap: 8, alignItems: 'flex-end' }}>
      <div style={{ flex: 1 }}>
        {disabled && disabledReason ? (
          <Tooltip title={disabledReason}>{input}</Tooltip>
        ) : (
          input
        )}
      </div>

      {isSending ? (
        <Button
          type="text"
          danger
          icon={<PauseCircleOutlined />}
          onClick={onCancel}
          aria-label="停止生成"
          style={{ flexShrink: 0 }}
        />
      ) : (
        <Button
          type="primary"
          icon={<SendOutlined />}
          onClick={handleSend}
          disabled={!value.trim() || disabled}
          aria-label="发送消息"
          style={{ flexShrink: 0 }}
        />
      )}
    </div>
  );
}
