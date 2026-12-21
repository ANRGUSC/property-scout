// Each trace owns a fresh deque. Priority orders maintain it in removal order.
use std::collections::VecDeque;
use std::io::{self, BufRead, Write};

fn offer(q: &mut VecDeque<char>, key: char, order: &str, overflow: &str, capacity: usize) {
    if order == "refresh" {
        if let Some(index) = q.iter().position(|&item| item == key) {
            q.remove(index);
        }
    }

    if q.len() >= capacity {
        match overflow {
            "front" => { q.pop_front(); }
            "back" => { q.pop_back(); }
            "reset" => q.clear(),
            "reject" => return,
            _ => panic!("unknown overflow"),
        }
    }

    match order {
        "fifo" | "refresh" => q.push_back(key),
        "lifo" => q.push_front(key),
        "ascending" => q.insert(q.partition_point(|&item| item <= key), key),
        "descending" => q.insert(q.partition_point(|&item| item >= key), key),
        _ => panic!("unknown order"),
    }
}

fn main() -> io::Result<()> {
    let mut out = io::BufWriter::new(io::stdout().lock());
    for line in io::stdin().lock().lines() {
        let line = line?;
        let mut fields = line.split(' ');
        let (order, overflow) = fields.next().unwrap().split_once('_').unwrap();
        let capacity = fields.next().unwrap().parse::<usize>().unwrap();
        let commands = fields.next().unwrap();
        let mut q = VecDeque::with_capacity(capacity);
        let mut taken = None;
        if commands != "-" {
            for event in commands.chars() {
                taken = match event {
                    'T' => q.pop_front(),
                    'X' => {
                        q.clear();
                        None
                    }
                    'A'..='C' => {
                        offer(&mut q, event, order, overflow, capacity);
                        None
                    }
                    _ => panic!("unknown event"),
                };
            }
        }

        write!(out, "[[")?;
        for (index, key) in q.iter().enumerate() {
            if index != 0 {
                write!(out, ",")?;
            }
            write!(out, "\"{}\"", key)?;
        }
        match taken {
            Some(key) => writeln!(out, "],\"{}\"]", key)?,
            None => writeln!(out, "],null]")?,
        }
    }
    out.flush()
}
