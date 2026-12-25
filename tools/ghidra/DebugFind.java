






import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.*;
import ghidra.program.model.address.*;
import ghidra.program.model.symbol.*;
import ghidra.program.model.data.*;
import java.io.*;
import java.util.*;
import java.util.regex.*;
public class DebugFind extends GhidraScript {
    public void run() throws Exception {
        String[] a = getScriptArgs();
        Pattern p = Pattern.compile("(?i)(debug|stage ?select|level ?select|map ?select|course ?select|scene ?select|"
            + "sound ?test|test ?mode|test ?menu|develop|cheat|invincib|all ?items|warp|free ?cam|no ?clip|god ?mode)");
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
            if (s.length() < 4 || !p.matcher(s).find()) continue;
            for (Reference r : rm.getReferencesTo(d.getAddress())) {
                Function f = fm.getFunctionContaining(r.getFromAddress());
                if (f == null) continue;
                hits.computeIfAbsent(f.getEntryPoint(), k -> new ArrayList<>()).add(s.replace('\n', ' ').replace('|', '/'));
            }
        }
        try (PrintWriter w = new PrintWriter(new FileWriter(a[0]))) {
            for (Map.Entry<Address, List<String>> e : hits.entrySet()) {
                Function f = fm.getFunctionAt(e.getKey());
                LinkedHashSet<String> uniq = new LinkedHashSet<>(e.getValue());
                w.println("D " + e.getKey() + " " + f.getBody().getNumAddresses() + " | " + String.join(" || ", uniq));
                int n = 0;
                for (Reference r : rm.getReferencesTo(f.getEntryPoint())) {
                    if (!r.getReferenceType().isCall() || n >= 12) continue;
                    Function c = fm.getFunctionContaining(r.getFromAddress());
                    if (c == null) continue;
                    n++;
                    w.println("C " + e.getKey() + " " + c.getEntryPoint() + " " + r.getFromAddress());

                    Instruction in = lst.getInstructionAt(r.getFromAddress());
                    List<Instruction> back = new ArrayList<>();
                    for (int k = 0; k < 16 && in != null; k++) {
                        in = in.getPrevious();
                        if (in == null || !c.getBody().contains(in.getAddress())) break;
                        back.add(in);
                    }
                    boolean branch = false;
                    for (Instruction b : back) {
                        String m = b.getMnemonicString();
                        if (m.startsWith("b") && !m.equals("bl") && !m.equals("b") && !m.startsWith("blr")) branch = true;
                        if (branch && (m.startsWith("lbz") || m.startsWith("lhz") || m.startsWith("lwz") || m.startsWith("lha"))) {
                            String ops = b.getDefaultOperandRepresentation(0) + "," + b.getDefaultOperandRepresentation(1);
                            w.println("G " + r.getFromAddress() + " " + b.getAddress() + " " + m + " " + ops.replace(' ', '_'));
                        }
                    }
                }
            }
        }
    }
}
