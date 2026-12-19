// Emit every call in ascending numerator order. Include the input in each row.
use std::io::{self, Write};

fn main() {
    let mut out: Vec<u8> = Vec::new();
    for s in 0u32..9001 {
        out.extend_from_slice(&s.to_le_bytes());
        out.extend_from_slice(&checked::label(s).to_le_bytes());
        out.extend_from_slice(&checked::width(s).to_le_bytes());
    }
    io::stdout().write_all(&out).unwrap();
}
