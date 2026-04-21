import {
  useState,
  useRef,
  useEffect,
  type KeyboardEvent,
  type ReactNode,
} from "react";

interface DropdownItem {
  label: string;
  value: string;
  disabled?: boolean;
}

interface DropdownProps {
  trigger: ReactNode;
  items: DropdownItem[];
  onSelect: (value: string) => void;
  /** Extra classes for the dropdown panel */
  className?: string;
  /** Alignment of the panel relative to the trigger */
  align?: "left" | "right";
}

/**
 * Accessible dropdown menu.
 *
 * Keyboard navigation:
 *  - Enter / Space on trigger → open
 *  - Arrow Down / Up → navigate items
 *  - Enter on item → select and close
 *  - Escape → close and return focus to trigger
 *  - Tab → close (natural focus movement)
 *
 * ARIA: role="menu", role="menuitem", aria-expanded, aria-haspopup
 */
export function Dropdown({
  trigger,
  items,
  onSelect,
  className = "",
  align = "left",
}: DropdownProps) {
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState<number>(-1);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);

  // Close when clicking outside
  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (
        panelRef.current &&
        !panelRef.current.contains(e.target as Node) &&
        !triggerRef.current?.contains(e.target as Node)
      ) {
        setOpen(false);
        setActiveIndex(-1);
      }
    };
    if (open) document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, [open]);

  const handleTriggerKeyDown = (e: KeyboardEvent<HTMLButtonElement>) => {
    if (e.key === "Enter" || e.key === " " || e.key === "ArrowDown") {
      e.preventDefault();
      setOpen(true);
      setActiveIndex(0);
    } else if (e.key === "Escape") {
      setOpen(false);
    }
  };

  const handleItemKeyDown = (e: KeyboardEvent<HTMLDivElement>, index: number) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActiveIndex((prev) => Math.min(prev + 1, items.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActiveIndex((prev) => Math.max(prev - 1, 0));
    } else if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      const item = items[index];
      if (item && !item.disabled) {
        onSelect(item.value);
        setOpen(false);
        triggerRef.current?.focus();
      }
    } else if (e.key === "Escape" || e.key === "Tab") {
      setOpen(false);
      setActiveIndex(-1);
      triggerRef.current?.focus();
    }
  };

  // Keep focus in sync with activeIndex
  useEffect(() => {
    if (open && activeIndex >= 0) {
      const items = panelRef.current?.querySelectorAll<HTMLDivElement>('[role="menuitem"]');
      items?.[activeIndex]?.focus();
    }
  }, [activeIndex, open]);

  return (
    <div className="relative inline-block">
      <button
        ref={triggerRef}
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        onKeyDown={handleTriggerKeyDown}
        onClick={() => {
          setOpen((prev) => !prev);
          setActiveIndex(-1);
        }}
        className="focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 focus-visible:ring-offset-2 rounded"
      >
        {trigger}
      </button>

      {open && (
        <div
          ref={panelRef}
          role="menu"
          aria-orientation="vertical"
          className={[
            "absolute z-50 mt-1 min-w-[10rem] rounded-xl",
            "bg-white dark:bg-gray-800",
            "border border-gray-200 dark:border-gray-700",
            "shadow-lg py-1",
            align === "right" ? "right-0" : "left-0",
            className,
          ]
            .filter(Boolean)
            .join(" ")}
        >
          {items.map((item, index) => (
            <div
              key={item.value}
              role="menuitem"
              tabIndex={item.disabled ? -1 : 0}
              aria-disabled={item.disabled}
              onKeyDown={(e) => handleItemKeyDown(e, index)}
              onClick={() => {
                if (!item.disabled) {
                  onSelect(item.value);
                  setOpen(false);
                  triggerRef.current?.focus();
                }
              }}
              className={[
                "px-4 py-2 text-sm cursor-pointer select-none",
                "focus:outline-none",
                item.disabled
                  ? "text-gray-400 dark:text-gray-600 cursor-not-allowed"
                  : "text-gray-700 dark:text-gray-200 hover:bg-gray-100 dark:hover:bg-gray-700 focus:bg-gray-100 dark:focus:bg-gray-700",
              ]
                .filter(Boolean)
                .join(" ")}
            >
              {item.label}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
