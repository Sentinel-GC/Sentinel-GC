




import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.*;
import ghidra.program.model.address.*;
import ghidra.program.model.symbol.*;
import ghidra.program.model.data.*;
import java.io.*;
import java.util.*;
import java.util.regex.*;
public class ErrFind extends GhidraScript {
    public void run() throws Exception {
        String[] a = getScriptArgs();
        Pattern p = Pattern.compile("(?i)(error|abort|fatal|panic|assert|halt|crash|exception|failed|failure|cannot|can't|unable)");
        Listing lst = currentProgram.getListing();
        ReferenceManager rm = currentProgram.getReferenceManager();
        FunctionManager fm = currentProgram.getFunctionManager();
        Map<Address, List<String>> hits = new TreeMap<>();
        for (Data d : lst.getDefinedData(true)) {
            if (!(d.getDataType() instanceof StringDataType || d.getDataType() instanceof TerminatedStringDataType
                  || d.getDataType().getName().toLowerCase().contains("string"))) continue;
            Object v = d.getValue();
            if (v == null) continue;
            String s = v.toString();
            if (s.length() < 6 || !p.matcher(s).find()) continue;
            for (Reference r : rm.getReferencesTo(d.getAddress())) {
                Function f = fm.getFunctionContaining(r.getFromAddress());
                if (f == null) continue;
                hits.computeIfAbsent(f.getEntryPoint(), k -> new ArrayList<>()).add(s.replace('\n', ' ').replace('|', '/'));
            }
        }
        try (PrintWriter w = new PrintWriter(new FileWriter(a[0]))) {
            for (Map.Entry<Address, List<String>> e : hits.entrySet()) {
                Function f = fm.getFunctionAt(e.getKey());
                int blr = 0, loops = 0, calls = 0;
                for (Instruction in : lst.getInstructions(f.getBody(), true)) {
                    String m = in.getMnemonicString();
                    if (m.equals("blr")) blr = 1;
                    if (m.equals("bl")) calls++;
                    if (m.equals("b")) {
                        Address[] fl = in.getFlows();
                        if (fl.length == 1 && f.getBody().contains(fl[0]) && fl[0].compareTo(in.getAddress()) <= 0) loops = 1;
                    }
                }
                LinkedHashSet<String> uniq = new LinkedHashSet<>(e.getValue());
                w.println("F " + e.getKey() + " " + f.getBody().getNumAddresses() + " " + blr + " " + loops + " " + calls
                          + " | " + String.join(" || ", uniq));
            }
        }
    }
}
