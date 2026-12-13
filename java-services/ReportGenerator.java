import java.sql.*;
import java.io.*;
import java.time.LocalDate;

public class ReportGenerator {
    
    private static final String DB_URL = "jdbc:mysql://localhost:3306/hospital_db";
    private static final String DB_USER = "root";
    private static final String DB_PASSWORD = "";

    public static void main(String[] args) {
        generateDailyReport();
    }

    public static void generateDailyReport() {
        try (Connection conn = DriverManager.getConnection(DB_URL, DB_USER, DB_PASSWORD)) {
            String query = "SELECT COUNT(*) as total, status FROM appointments WHERE date = ? GROUP BY status";
            PreparedStatement stmt = conn.prepareStatement(query);
            stmt.setDate(1, Date.valueOf(LocalDate.now()));
            
            ResultSet rs = stmt.executeQuery();
            
            System.out.println("=== Daily Appointment Report ===");
            System.out.println("Date: " + LocalDate.now());
            System.out.println("--------------------------------");
            
            while (rs.next()) {
                System.out.println(rs.getString("status") + ": " + rs.getInt("total"));
            }
            
            exportToCSV(rs);
            
        } catch (SQLException e) {
            System.err.println("Database error: " + e.getMessage());
        }
    }

    private static void exportToCSV(ResultSet rs) {
        try (FileWriter writer = new FileWriter("daily_report_" + LocalDate.now() + ".csv")) {
            writer.write("Status,Count\n");
            rs.beforeFirst();
            while (rs.next()) {
                writer.write(rs.getString("status") + "," + rs.getInt("total") + "\n");
            }
            System.out.println("Report exported to CSV successfully!");
        } catch (Exception e) {
            System.err.println("Export error: " + e.getMessage());
        }
    }
}
