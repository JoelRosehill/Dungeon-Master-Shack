import curses
import os
import pyperclip

FILE_NAME = "tasks.csv"

def load_tasks():
    if not os.path.exists(FILE_NAME):
        open(FILE_NAME, 'w').close()
        return []
        
    tasks = []
    with open(FILE_NAME, mode='r', encoding='utf-8') as f:
        lines = f.readlines()
        
    current_task = {}
    
    for line in lines:
        stripped = line.strip()
        
        if not stripped:
            if current_task:
                if "desc" not in current_task:
                    current_task["desc"] = ""
                tasks.append(current_task)
                current_task = {}
            continue
            
        if "title" not in current_task:
            if stripped.startswith("[x] "):
                current_task["done"] = "True"
                current_task["title"] = stripped[4:]
            else:
                current_task["done"] = "False"
                current_task["title"] = stripped
        elif "desc" not in current_task:
            current_task["desc"] = stripped
            
    if current_task:
        if "desc" not in current_task:
            current_task["desc"] = ""
        tasks.append(current_task)
        
    return tasks

def save_tasks(tasks):
    with open(FILE_NAME, mode='w', encoding='utf-8') as f:
        for task in tasks:
            prefix = "[x] " if task["done"] == "True" else ""
            f.write(f"{prefix}{task['title']}\n")
            
            if task["desc"]:
                f.write(f"{task['desc']}\n")
                
            f.write("\n")

def main(stdscr):
    curses.curs_set(0)  
    stdscr.nodelay(0)   
    
    tasks = load_tasks()
    current_row = 0
    top_row = 0  # this is our new camera offset
    status_msg = ""

    while True:
        stdscr.clear()
        height, width = stdscr.getmaxyx()
        
        # calculate exactly how many tasks can fit safely on the current screen size
        max_visible_tasks = max(1, (height - 6) // 3)

        # --- DYNAMIC CAMERA SCROLL LOGIC ---
        # if the cursor moves below the camera lens, push the lens down
        if current_row >= top_row + max_visible_tasks:
            top_row = current_row - max_visible_tasks + 1
        # if the cursor moves above the camera lens, pull the lens up
        elif current_row < top_row:
            top_row = current_row

        header = " DUNGEON MASTER SHACK: MILESTONE TRACKER "
        stdscr.addstr(0, 0, header, curses.A_REVERSE | curses.A_BOLD)
        stdscr.addstr(1, 0, "arrows to navigate. ENTER to toggle. 'c' to copy. 'q' to quit.")
        
        # visual scrollbar indicator
        scroll_info = f" [showing {top_row + 1}-{min(top_row + max_visible_tasks, len(tasks))} of {len(tasks)}] " if tasks else ""
        stdscr.addstr(2, 0, ("*" * (width - len(scroll_info))) + scroll_info)

        if not tasks:
            stdscr.addstr(4, 2, "your board is empty! paste some tasks into tasks.csv and restart.", curses.A_BOLD)
        else:
            # only render the tasks that are currently inside the camera lens
            visible_tasks = tasks[top_row : top_row + max_visible_tasks]
            
            for idx, task in enumerate(visible_tasks):
                actual_idx = top_row + idx  # map the screen index back to the real list index
                y_pos = 4 + (idx * 3) 
                
                is_selected = (actual_idx == current_row)
                checkbox = "[x]" if task["done"] == "True" else "[ ]"
                
                attr = curses.A_REVERSE if is_selected else curses.A_NORMAL
                
                # print title
                stdscr.addstr(y_pos, 2, f"{checkbox} {task['title']}", attr | curses.A_BOLD)
                
                # print description, truncating it so it doesn't wrap off the screen
                desc_text = task['desc'][:width-10]
                stdscr.addstr(y_pos+1, 6, desc_text, attr)

        if status_msg:
            stdscr.addstr(height - 1, 2, status_msg, curses.A_BOLD)

        stdscr.refresh()
        
        key = stdscr.getch()
        
        if key != -1:
            status_msg = ""
        
        if tasks:
            if key == curses.KEY_UP and current_row > 0:
                current_row -= 1
            elif key == curses.KEY_DOWN and current_row < len(tasks) - 1:
                current_row += 1
            elif key in [10, 13]: 
                current_status = tasks[current_row]["done"]
                tasks[current_row]["done"] = "False" if current_status == "True" else "True"
                save_tasks(tasks) 
            elif key == ord('c'):
                task = tasks[current_row]
                checkbox = "[x]" if task["done"] == "True" else "[ ]"
                copy_text = f"{checkbox} {task['title']}\n{task['desc']}".strip()
                pyperclip.copy(copy_text)
                status_msg = "copied to clipboard!"
        
        if key == ord('q'):
            break 

if __name__ == "__main__":
    curses.wrapper(main)