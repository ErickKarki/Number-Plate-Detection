$(document).ready(function () {
  function fetchRecords() {
    // Add subtle loading indicator
    const tbody = $(".records-table tbody");
    if (tbody.children().length === 0) {
      tbody.html(`
        <tr>
          <td colspan="3" style="text-align: center; color: var(--text-secondary); padding: 2rem;">
            <i class="fas fa-spinner fa-spin"></i> Loading records...
          </td>
        </tr>
      `);
    }
    
    $.ajax({
      url: "/api/records/",
      method: "GET",
      success: function (data) {
        const lastFiveRecords = data.slice(-5);

        const tbody = $(".records-table tbody");
        tbody.empty();

        lastFiveRecords.forEach(function (record, index) {
          const row = $("<tr>");
          row.append($("<td>").html(`<span class="license-plate">${record.licenseplate_no || 'N/A'}</span>`));
          
          // Get speed limit from station (default to 50 if not available)
          const speedLimit = (record.stationID && record.stationID.speed_limit) ? record.stationID.speed_limit : 50;
          const speed = record.speed || 0;
          
          // Add speed with appropriate styling
          const speedClass = speed > speedLimit ? 'speed-danger' : (speed > speedLimit - 10 ? 'speed-warning' : 'speed-normal');
          row.append($("<td>").html(`<span class="${speedClass}">${speed}</span>`));
          
          // Add status with appropriate styling
          const status = speed > speedLimit ? 'Violation' : 'Normal';
          const statusClass = speed > speedLimit ? 'speed-danger' : 'speed-normal';
          row.append($("<td>").html(`<span class="${statusClass}">${status}</span>`));

          tbody.append(row);
        });

      },
      error: function (xhr, status, error) {
        console.log("Error fetching records:", {
          status: status,
          error: error,
          readyState: xhr.readyState
        });
        
        // Show error message in table if fetch fails
        const tbody = $(".records-table tbody");
        if (tbody.children().length === 0) {
          tbody.html(`
            <tr>
              <td colspan="3" style="text-align: center; color: var(--text-secondary); padding: 2rem;">
                <i class="fas fa-exclamation-triangle"></i> Unable to load records
              </td>
            </tr>
          `);
        }
      },
    });
  }

  // Initial fetch when the page loads
  fetchRecords();

  // Fetch records periodically (every 3 seconds) for real-time updates
  setInterval(fetchRecords, 3000); // Optimized interval to reduce server load while maintaining responsiveness
});