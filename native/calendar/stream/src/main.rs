// Rattle's Rust dialect. Read YYYY (little endian u16), MM, DD and return
// one signed little endian i64 for each record, preserving order.
use std::io::{self, Read, Write};

fn main() {
    let mut input = Vec::new();
    io::stdin().read_to_end(&mut input).unwrap();
    let mut output: Vec<u8> = Vec::new();
    let mut at = 0;
    while at < input.len() {
        let year = u16::from_le_bytes([input[at], input[at + 1]]) as u32;
        let value = checked::day(year, input[at + 2], input[at + 3]);
        output.extend_from_slice(&value.to_le_bytes());
        at += 4;
    }
    io::stdout().write_all(&output).unwrap();
}
